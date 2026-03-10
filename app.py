import streamlit as st
import requests
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta

# ─── Config ───────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Robô de Câmbio",
    page_icon="💱",
    layout="wide",
)

st.markdown("""
<style>
    .stApp { background-color: #060911; color: #ccc; }
    .metric-card {
        background: #0a0e1a; border: 1px solid #1e2840;
        border-radius: 8px; padding: 16px; text-align: center;
    }
    .buy  { color: #00ff88; font-weight: bold; font-size: 1.3rem; }
    .sell { color: #ff4455; font-weight: bold; font-size: 1.3rem; }
    .hold { color: #888;    font-weight: bold; font-size: 1.3rem; }
</style>
""", unsafe_allow_html=True)


# ─── Helpers ──────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)   # cache 5 min
def fetch_rates(currency: str, days: int) -> pd.DataFrame:
    end   = datetime.today()
    start = end - timedelta(days=days)
    url   = (f"https://api.frankfurter.app/"
             f"{start.strftime('%Y-%m-%d')}..{end.strftime('%Y-%m-%d')}"
             f"?from={currency}&to=BRL")
    resp  = requests.get(url, timeout=10)
    resp.raise_for_status()
    rates = resp.json()["rates"]
    df = pd.DataFrame(
        [(date, vals["BRL"]) for date, vals in sorted(rates.items())],
        columns=["date", "price"]
    )
    df["date"] = pd.to_datetime(df["date"])
    return df


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["sma20"] = df["price"].rolling(20).mean()
    df["sma50"] = df["price"].rolling(50).mean()

    # RSI 14
    delta  = df["price"].diff()
    gain   = delta.clip(lower=0).rolling(14).mean()
    loss   = (-delta.clip(upper=0)).rolling(14).mean()
    rs     = gain / loss.replace(0, float("nan"))
    df["rsi"] = 100 - (100 / (1 + rs))

    # Sinais
    prev_sma20 = df["sma20"].shift(1)
    prev_sma50 = df["sma50"].shift(1)
    cross_up   = (df["sma20"] > df["sma50"]) & (prev_sma20 <= prev_sma50)
    cross_down = (df["sma20"] < df["sma50"]) & (prev_sma20 >= prev_sma50)
    oversold   = df["rsi"] < 35
    overbought = df["rsi"] > 65

    df["signal"] = "HOLD"
    df.loc[(cross_up   & (df["rsi"] < 60)) | oversold,   "signal"] = "BUY"
    df.loc[(cross_down & (df["rsi"] > 40)) | overbought, "signal"] = "SELL"
    return df


def build_chart(df: pd.DataFrame, color: str) -> go.Figure:
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        row_heights=[0.7, 0.3], vertical_spacing=0.05,
        subplot_titles=("Cotação + Médias Móveis", "RSI (14)")
    )

    fill_colors = {"#00ff88": "rgba(0,255,136,0.07)", "#4da6ff": "rgba(77,166,255,0.07)"}
    fillcolor = fill_colors.get(color, "rgba(100,100,255,0.07)")

    # Preço
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["price"], name="Cotação",
        line=dict(color=color, width=1.5),
        fill="tozeroy", fillcolor=fillcolor,
    ), row=1, col=1)

    # SMA
    fig.add_trace(go.Scatter(x=df["date"], y=df["sma20"], name="SMA 20",
        line=dict(color="#ffd700", width=1.2, dash="dot")), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["date"], y=df["sma50"], name="SMA 50",
        line=dict(color="#ff7c44", width=1.2, dash="dot")), row=1, col=1)

    # Marcadores BUY / SELL
    buys  = df[df["signal"] == "BUY"]
    sells = df[df["signal"] == "SELL"]
    fig.add_trace(go.Scatter(
        x=buys["date"], y=buys["price"], mode="markers", name="BUY",
        marker=dict(symbol="triangle-up", color="#00ff88", size=10)
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=sells["date"], y=sells["price"], mode="markers", name="SELL",
        marker=dict(symbol="triangle-down", color="#ff4455", size=10)
    ), row=1, col=1)

    # RSI
    fig.add_trace(go.Scatter(x=df["date"], y=df["rsi"], name="RSI",
        line=dict(color="#c084fc", width=1.5)), row=2, col=1)
    fig.add_hline(y=70, line_dash="dot", line_color="#ff4455", opacity=0.5, row=2, col=1)
    fig.add_hline(y=30, line_dash="dot", line_color="#00ff88", opacity=0.5, row=2, col=1)
    fig.add_hrect(y0=30, y1=70, fillcolor="white", opacity=0.02, row=2, col=1)

    fig.update_layout(
        height=520, paper_bgcolor="#080c18", plot_bgcolor="#080c18",
        font=dict(color="#778", family="monospace", size=11),
        legend=dict(bgcolor="#0a0e1a", bordercolor="#1e2840", borderwidth=1),
        xaxis=dict(gridcolor="#111827"), yaxis=dict(gridcolor="#111827"),
        xaxis2=dict(gridcolor="#111827"), yaxis2=dict(gridcolor="#111827", range=[0, 100]),
        margin=dict(t=40, b=10, l=10, r=10),
    )
    return fig


# ─── UI ───────────────────────────────────────────────────────────────────────
st.markdown("## 💱 Robô de Câmbio — USD & EUR / BRL")
st.markdown("---")

col_cfg1, col_cfg2, col_cfg3 = st.columns([2, 2, 1])
with col_cfg1:
    currency = st.selectbox("Moeda", ["USD", "EUR"],
                             format_func=lambda x: "🇺🇸 Dólar (USD/BRL)" if x == "USD" else "🇪🇺 Euro (EUR/BRL)")
with col_cfg2:
    days = st.select_slider("Período", options=[30, 60, 90, 180], value=90,
                             format_func=lambda x: f"{x} dias")
with col_cfg3:
    st.markdown("<br>", unsafe_allow_html=True)
    refresh = st.button("↻ Atualizar", use_container_width=True)

if refresh:
    st.cache_data.clear()

color_map = {"USD": "#00ff88", "EUR": "#4da6ff"}
color = color_map[currency]

# ─── Load data ────────────────────────────────────────────────────────────────
with st.spinner("Buscando cotações..."):
    try:
        df = fetch_rates(currency, days)
        df = add_indicators(df)
    except Exception as e:
        st.error(f"Erro ao buscar dados: {e}")
        st.stop()

last    = df.iloc[-1]
prev    = df.iloc[-2]
change  = (last["price"] - prev["price"]) / prev["price"] * 100
signals = df[df["signal"].isin(["BUY", "SELL"])]

# ─── Metrics ──────────────────────────────────────────────────────────────────
m1, m2, m3, m4, m5 = st.columns(5)

with m1:
    st.metric("Cotação atual", f"R$ {last['price']:.4f}",
              f"{change:+.3f}% vs ontem")
with m2:
    rsi_val = last["rsi"]
    rsi_status = "Sobrecomprado ⚠️" if rsi_val > 65 else "Sobrevendido ✅" if rsi_val < 35 else "Neutro"
    st.metric("RSI (14)", f"{rsi_val:.1f}", rsi_status)
with m3:
    st.metric("SMA 20", f"R$ {last['sma20']:.4f}" if pd.notna(last['sma20']) else "—")
with m4:
    st.metric("SMA 50", f"R$ {last['sma50']:.4f}" if pd.notna(last['sma50']) else "—")
with m5:
    signal = last["signal"]
    css    = signal.lower()
    st.markdown(f"**Sinal atual**")
    labels = {'BUY': '▲ COMPRAR', 'SELL': '▼ VENDER', 'HOLD': '■ AGUARDAR'}
    st.markdown(f"<div class='{css}'>{labels[signal]}</div>",
                unsafe_allow_html=True)

st.markdown("---")

# ─── Chart ────────────────────────────────────────────────────────────────────
st.plotly_chart(build_chart(df, color), use_container_width=True)

# ─── Signal history ───────────────────────────────────────────────────────────
st.markdown("### 📋 Histórico de Sinais")

if signals.empty:
    st.info("Nenhum sinal gerado no período selecionado.")
else:
    tbl = signals[["date", "price", "rsi", "sma20", "sma50", "signal"]].copy()
    tbl = tbl.sort_values("date", ascending=False).head(20)
    tbl["date"]   = tbl["date"].dt.strftime("%d/%m/%Y")
    tbl["price"]  = tbl["price"].map("R$ {:.4f}".format)
    tbl["rsi"]    = tbl["rsi"].map("{:.1f}".format)
    tbl["sma20"]  = tbl["sma20"].map("R$ {:.4f}".format)
    tbl["sma50"]  = tbl["sma50"].map("R$ {:.4f}".format)
    tbl.columns   = ["Data", "Cotação", "RSI", "SMA 20", "SMA 50", "Sinal"]

    def color_signal(val):
        if val == "BUY":  return "background-color:#00ff8822; color:#00ff88"
        if val == "SELL": return "background-color:#ff445522; color:#ff4455"
        return ""

    styled = tbl.style.applymap(color_signal, subset=["Sinal"])
    st.dataframe(styled, use_container_width=True, hide_index=True)

# ─── Footer ───────────────────────────────────────────────────────────────────
st.markdown("---")
st.caption("📡 Dados: Frankfurter API (ECB) · Indicadores: SMA20, SMA50, RSI(14) · ⚠️ Não é recomendação financeira.")