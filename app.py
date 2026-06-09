import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
from openai import OpenAI
import PyPDF2
import io
import feedparser
import urllib.parse
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import requests

st.set_page_config(
    page_title="국내 주식 대시보드",
    page_icon="📈",
    layout="wide",
)

STOCKS = {
    "삼성전자":       "005930.KS",
    "SK하이닉스":     "000660.KS",
    "LG에너지솔루션":  "373220.KS",
    "삼성바이오로직스": "207940.KS",
    "현대차":         "005380.KS",
    "기아":           "000270.KS",
    "POSCO홀딩스":    "005490.KS",
    "셀트리온":        "068270.KS",
    "카카오":          "035720.KS",
    "네이버(NAVER)":   "035420.KS",
}

# OpenDART 설정
DART_API_KEY = "d210f90b4f252e82f4dd208e5450acfd9fc37f02"
DART_BASE    = "https://opendart.fss.or.kr/api"

DART_CORP_CODE = {
    "삼성전자":       "00126380",
    "SK하이닉스":     "00164779",
    "LG에너지솔루션":  "01515323",
    "삼성바이오로직스": "00877059",
    "현대차":         "00164742",
    "기아":           "00106641",
    "POSCO홀딩스":    "00155319",
    "셀트리온":        "00413046",
    "카카오":          "00258801",
    "네이버(NAVER)":   "00266961",
}

DART_REPORT_TYPES = {
    "전체":      "",
    "정기공시":   "A",
    "주요사항":   "B",
    "발행공시":   "C",
    "지분공시":   "D",
    "기타공시":   "E",
    "외부감사":   "F",
    "펀드공시":   "G",
    "자산유동화":  "H",
    "거래소공시":  "I",
    "공정위공시":  "J",
}

STOCK_KEYWORDS = {
    "삼성전자":       "삼성전자",
    "SK하이닉스":     "SK하이닉스",
    "LG에너지솔루션":  "LG에너지솔루션",
    "삼성바이오로직스": "삼성바이오로직스",
    "현대차":         "현대자동차",
    "기아":           "기아자동차",
    "POSCO홀딩스":    "POSCO",
    "셀트리온":        "셀트리온",
    "카카오":          "카카오",
    "네이버(NAVER)":   "네이버",
}

PERIOD_OPTIONS = {
    "1개월": "1mo",
    "3개월": "3mo",
    "6개월": "6mo",
    "1년":   "1y",
    "2년":   "2y",
}

# ── 페이지 타이틀 ──────────────────────────────────────────────────────────────
st.title("📈 국내 주식 대시보드")
st.caption("KOSPI 주요 종목 10개의 실시간 데이터")

# ── 사이드바 ───────────────────────────────────────────────────────────────────
st.sidebar.header("설정")

st.sidebar.divider()
st.sidebar.subheader("🤖 AI 챗봇 설정")
openai_api_key = st.sidebar.text_input(
    "OpenAI API Key",
    type="password",
    placeholder="sk-...",
    help="GPT-4o-mini 챗봇 사용을 위해 API 키를 입력하세요.",
)

st.sidebar.divider()
st.sidebar.subheader("📧 이메일 설정")
smtp_sender = st.sidebar.text_input(
    "발신 Gmail 주소",
    placeholder="example@gmail.com",
    help="Gmail 계정 주소를 입력하세요.",
)
smtp_app_password = st.sidebar.text_input(
    "앱 비밀번호",
    type="password",
    placeholder="xxxx xxxx xxxx xxxx",
    help="Google 계정 → 보안 → 앱 비밀번호에서 발급한 16자리 비밀번호",
)

st.sidebar.divider()
selected_names = st.sidebar.multiselect(
    "종목 선택",
    options=list(STOCKS.keys()),
    default=list(STOCKS.keys())[:5],
)
selected_period_label = st.sidebar.selectbox("기간", list(PERIOD_OPTIONS.keys()), index=2)
selected_period = PERIOD_OPTIONS[selected_period_label]
chart_type = st.sidebar.radio("차트 유형", ["캔들스틱", "라인차트"])

if not selected_names:
    st.warning("종목을 최소 1개 이상 선택해주세요.")
    st.stop()

selected_tickers = {name: STOCKS[name] for name in selected_names}

# ── 데이터 수집 ────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def fetch_data(tickers: dict, period: str):
    data = {}
    for name, ticker in tickers.items():
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(period=period)
            raw = stock.fast_info
            info = {}
            for key in ("last_price", "previous_close", "market_cap", "currency"):
                try:
                    val = raw[key]
                    info[key] = float(val) if isinstance(val, (int, float)) else val
                except Exception:
                    info[key] = None
            data[name] = {"history": hist, "info": info}
        except Exception as e:
            data[name] = {"history": pd.DataFrame(), "info": None, "error": str(e)}
    return data

with st.spinner("데이터를 불러오는 중..."):
    stock_data = fetch_data(selected_tickers, selected_period)

# ── 요약 카드 ──────────────────────────────────────────────────────────────────
st.subheader("📊 종목 요약")
cols = st.columns(min(len(selected_names), 5))
for i, name in enumerate(selected_names):
    info = stock_data[name]["info"]
    hist = stock_data[name]["history"]
    col = cols[i % len(cols)]
    with col:
        if info is not None and isinstance(info, dict) and not hist.empty:
            current = hist["Close"].iloc[-1]
            prev = hist["Close"].iloc[-2] if len(hist) > 1 else current
            change = current - prev
            pct = change / prev * 100
            arrow = "▲" if change >= 0 else "▼"
            color = "normal" if change >= 0 else "inverse"
            st.metric(
                label=name,
                value=f"{current:,.0f}원",
                delta=f"{arrow} {abs(change):,.0f} ({pct:+.2f}%)",
                delta_color=color,
            )
        else:
            st.metric(label=name, value="데이터 없음")

st.divider()

# ── 개별 종목 차트 ─────────────────────────────────────────────────────────────
st.subheader("📉 종목별 주가 차트")
for name in selected_names:
    hist = stock_data[name]["history"]
    if hist.empty:
        st.warning(f"{name}: 데이터를 불러올 수 없습니다.")
        continue

    with st.expander(f"{name} ({selected_tickers[name]})", expanded=(name == selected_names[0])):
        fig = go.Figure()
        if chart_type == "캔들스틱":
            fig.add_trace(go.Candlestick(
                x=hist.index, open=hist["Open"], high=hist["High"],
                low=hist["Low"], close=hist["Close"], name=name,
                increasing_line_color="#e74c3c", decreasing_line_color="#3498db",
            ))
        else:
            fig.add_trace(go.Scatter(
                x=hist.index, y=hist["Close"], mode="lines", name=name,
                line=dict(color="#e74c3c", width=2),
            ))

        if len(hist) >= 20:
            ma20 = hist["Close"].rolling(20).mean()
            fig.add_trace(go.Scatter(
                x=hist.index, y=ma20, mode="lines", name="MA20",
                line=dict(color="orange", width=1.5, dash="dot"),
            ))

        fig.update_layout(
            height=400, margin=dict(l=0, r=0, t=30, b=0),
            xaxis_rangeslider_visible=False,
            legend=dict(orientation="h", yanchor="bottom", y=1.02),
            plot_bgcolor="white", paper_bgcolor="white",
        )
        fig.update_xaxes(showgrid=True, gridcolor="#f0f0f0")
        fig.update_yaxes(showgrid=True, gridcolor="#f0f0f0", tickformat=",")
        st.plotly_chart(fig, use_container_width=True)

        vol_fig = go.Figure(go.Bar(
            x=hist.index, y=hist["Volume"], name="거래량", marker_color="#aaaaaa",
        ))
        vol_fig.update_layout(
            height=150, margin=dict(l=0, r=0, t=10, b=0),
            plot_bgcolor="white", paper_bgcolor="white", showlegend=False,
        )
        vol_fig.update_xaxes(showgrid=False)
        vol_fig.update_yaxes(showgrid=True, gridcolor="#f0f0f0")
        st.plotly_chart(vol_fig, use_container_width=True)

st.divider()

# ── 수익률 비교 ────────────────────────────────────────────────────────────────
st.subheader("📊 수익률 비교 (기간 내 누적)")
returns = {}
for name in selected_names:
    hist = stock_data[name]["history"]
    if not hist.empty and len(hist) > 1:
        returns[name] = hist["Close"] / hist["Close"].iloc[0] * 100

if returns:
    ret_df = pd.DataFrame(returns)
    fig_ret = px.line(ret_df, labels={"value": "수익률 지수 (기준=100)", "index": "날짜", "variable": "종목"})
    fig_ret.add_hline(y=100, line_dash="dash", line_color="gray", opacity=0.5)
    fig_ret.update_layout(height=400, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig_ret, use_container_width=True)

st.divider()

# ── 원시 데이터 테이블 ─────────────────────────────────────────────────────────
st.subheader("🗂 원시 데이터")
tab_names = selected_names[:8]
tabs = st.tabs(tab_names)
for tab, name in zip(tabs, tab_names):
    with tab:
        hist = stock_data[name]["history"]
        if not hist.empty:
            display = hist[["Open", "High", "Low", "Close", "Volume"]].copy()
            display.index = display.index.strftime("%Y-%m-%d")
            display.columns = ["시가", "고가", "저가", "종가", "거래량"]
            display = display.sort_index(ascending=False)
            st.dataframe(display.style.format("{:,.0f}"), use_container_width=True)
        else:
            st.info("데이터가 없습니다.")

st.divider()

# ── DART 공시 정보 ─────────────────────────────────────────────────────────────
st.subheader("🏛 전자공시(DART) 공시 정보")
st.caption("금융감독원 전자공시시스템(DART) API를 통해 기업 공시를 조회합니다.")

@st.cache_data(ttl=600)
def fetch_dart_disclosures(corp_code: str, bgn_de: str, end_de: str, pblntf_ty: str = "") -> list:
    params = {
        "crtfc_key": DART_API_KEY,
        "corp_code": corp_code,
        "bgn_de": bgn_de,
        "end_de": end_de,
        "page_count": 20,
    }
    if pblntf_ty:
        params["pblntf_ty"] = pblntf_ty
    try:
        res = requests.get(f"{DART_BASE}/list.json", params=params, timeout=10)
        data = res.json()
        if data.get("status") == "000":
            return data.get("list", [])
    except Exception:
        pass
    return []

@st.cache_data(ttl=3600)
def fetch_dart_company_info(corp_code: str) -> dict:
    try:
        res = requests.get(
            f"{DART_BASE}/company.json",
            params={"crtfc_key": DART_API_KEY, "corp_code": corp_code},
            timeout=10,
        )
        data = res.json()
        if data.get("status") == "000":
            return data
    except Exception:
        pass
    return {}

dart_c1, dart_c2, dart_c3, dart_c4 = st.columns([2, 1, 1, 1])
with dart_c1:
    dart_target = st.selectbox("조회 종목", options=selected_names, key="dart_target")
with dart_c2:
    dart_report_type_label = st.selectbox("공시 유형", list(DART_REPORT_TYPES.keys()), key="dart_rtype")
with dart_c3:
    dart_bgn = st.date_input("시작일", value=datetime.now().replace(month=1, day=1), key="dart_bgn")
with dart_c4:
    dart_end = st.date_input("종료일", value=datetime.now(), key="dart_end")

dart_corp_code = DART_CORP_CODE.get(dart_target, "")
dart_pblntf_ty = DART_REPORT_TYPES[dart_report_type_label]

if dart_corp_code:
    dart_tab1, dart_tab2 = st.tabs(["📋 공시 목록", "🏢 기업 기본정보"])

    with dart_tab1:
        with st.spinner("공시 목록 조회 중..."):
            disclosures = fetch_dart_disclosures(
                dart_corp_code,
                dart_bgn.strftime("%Y%m%d"),
                dart_end.strftime("%Y%m%d"),
                dart_pblntf_ty,
            )
        if disclosures:
            st.caption(f"총 **{len(disclosures)}건** 조회됨 (최대 20건)")
            for item in disclosures:
                rcept_no = item.get("rcept_no", "")
                title    = item.get("report_nm", "")
                rcept_dt = item.get("rcept_dt", "")
                flr_nm   = item.get("flr_nm", "")
                rm       = item.get("rm", "")
                dart_url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
                if len(rcept_dt) == 8:
                    rcept_dt = f"{rcept_dt[:4]}-{rcept_dt[4:6]}-{rcept_dt[6:]}"
                badge = "🔄 " if "정정" in title else ("📎 " if "첨부" in rm else "")
                col_title, col_meta = st.columns([5, 1])
                with col_title:
                    st.markdown(f"{badge}**[{title}]({dart_url})**")
                with col_meta:
                    st.caption(f"📅 {rcept_dt}")
                    st.caption(f"✍️ {flr_nm}")
                st.divider()
        else:
            st.info("조회된 공시가 없습니다. 기간이나 유형을 변경해보세요.")

    with dart_tab2:
        with st.spinner("기업 정보 조회 중..."):
            corp_info = fetch_dart_company_info(dart_corp_code)
        if corp_info:
            fi1, fi2 = st.columns(2)
            fields_left = [
                ("법인명",       "corp_name"),
                ("영문명",       "corp_name_eng"),
                ("종목코드",     "stock_code"),
                ("법인구분",     "corp_cls"),
                ("대표이사",     "ceo_nm"),
                ("법인등록번호", "jurir_no"),
                ("사업자번호",   "bizr_no"),
            ]
            fields_right = [
                ("업종",         "induty_code"),
                ("설립일",       "est_dt"),
                ("결산월",       "acc_mt"),
                ("홈페이지",     "hm_url"),
                ("IR 홈페이지",  "ir_url"),
                ("전화번호",     "phn_no"),
                ("주소",         "adres"),
            ]
            with fi1:
                for label, key in fields_left:
                    val = corp_info.get(key, "-") or "-"
                    st.markdown(f"**{label}**: {val}")
            with fi2:
                for label, key in fields_right:
                    val = corp_info.get(key, "-") or "-"
                    if key in ("hm_url", "ir_url") and val not in ("-", ""):
                        st.markdown(f"**{label}**: [{val}]({val})")
                    else:
                        st.markdown(f"**{label}**: {val}")
        else:
            st.info("기업 정보를 불러올 수 없습니다.")
else:
    st.warning("선택된 종목의 DART 기업코드가 없습니다.")

st.divider()

# ── 기업 뉴스 ──────────────────────────────────────────────────────────────────
st.subheader("📰 기업 관련 뉴스")

@st.cache_data(ttl=600)
def fetch_news(company_name: str, keyword: str, max_items: int = 8):
    encoded = urllib.parse.quote(keyword)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    feed = feedparser.parse(url)
    results = []
    for entry in feed.entries[:max_items]:
        try:
            pub_dt = datetime(*entry.published_parsed[:6])
            pub_str = pub_dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            pub_str = entry.get("published", "")
        source = entry.get("source", {}).get("title", "알 수 없음")
        results.append({
            "제목": entry.get("title", ""),
            "출처": source,
            "게시일": pub_str,
            "링크": entry.get("link", ""),
        })
    return results

news_col1, news_col2 = st.columns([2, 1])
with news_col1:
    news_target = st.selectbox("종목 선택", options=selected_names, key="news_target", label_visibility="collapsed")
with news_col2:
    news_count = st.slider("최대 기사 수", 3, 15, 8, key="news_count")

if news_target:
    keyword = STOCK_KEYWORDS.get(news_target, news_target)
    with st.spinner(f"{news_target} 뉴스 검색 중..."):
        news_items = fetch_news(news_target, keyword, news_count)

    news_left, news_right = st.columns([1, 1], gap="large")

    with news_left:
        st.markdown("#### 최신 뉴스 목록")
        if news_items:
            for i, item in enumerate(news_items):
                col_main, col_meta = st.columns([4, 1])
                with col_main:
                    st.markdown(f"**[{item['제목']}]({item['링크']})**")
                with col_meta:
                    st.caption(f"📰 {item['출처']}")
                    st.caption(f"🕐 {item['게시일']}")
                if i < len(news_items) - 1:
                    st.divider()
        else:
            st.info("뉴스를 불러올 수 없습니다. 잠시 후 다시 시도해주세요.")

    with news_right:
        st.markdown("#### 🤖 뉴스 AI 분석")
        if not openai_api_key:
            st.info("사이드바에 OpenAI API 키를 입력하면 뉴스 챗봇을 사용할 수 있습니다.")
        elif not news_items:
            st.warning("뉴스 데이터가 없어 챗봇을 사용할 수 없습니다.")
        else:
            def build_news_context(items: list, company: str) -> str:
                lines = [
                    f"회사명: {company}",
                    f"수집일시: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                    f"뉴스 수: {len(items)}건", "",
                    "=== 최신 뉴스 헤드라인 ===",
                ]
                for idx, it in enumerate(items, 1):
                    lines.append(f"{idx}. [{it['게시일']}] {it['제목']} (출처: {it['출처']})")
                return "\n".join(lines)

            NEWS_SYSTEM_PROMPT = """당신은 주식·경제 전문 뉴스 분석가입니다.
제공된 뉴스 헤드라인을 바탕으로 해당 기업의 현황, 이슈, 전망 등을 분석해 답변하세요.
헤드라인에 없는 내용은 추측하지 말고, 근거가 되는 기사를 번호로 인용하세요.
투자 결정은 사용자 본인의 판단임을 항상 언급하세요.
한국어로 답변하세요."""

            prev_target = st.session_state.get("news_chat_target")
            if prev_target != news_target:
                st.session_state.news_messages = []
                st.session_state.news_chat_target = news_target

            if "news_messages" not in st.session_state:
                st.session_state.news_messages = []

            news_chat_box = st.container(height=380)
            with news_chat_box:
                if not st.session_state.news_messages:
                    st.markdown("**질문 예시**")
                    for ex in ["최근 뉴스를 요약해주세요.", "주요 이슈나 리스크가 있나요?",
                               "긍정적/부정적 뉴스를 구분해주세요.", "향후 주가에 영향을 줄 뉴스가 있나요?"]:
                        st.markdown(f"- {ex}")
                for msg in st.session_state.news_messages:
                    with st.chat_message(msg["role"]):
                        st.markdown(msg["content"])

            if prompt := st.chat_input(f"{news_target} 뉴스에 대해 질문하세요...", key="news_input"):
                st.session_state.news_messages.append({"role": "user", "content": prompt})
                with news_chat_box:
                    with st.chat_message("user"):
                        st.markdown(prompt)

                news_context = build_news_context(news_items, news_target)
                api_messages = [
                    {"role": "system", "content": NEWS_SYSTEM_PROMPT},
                    {"role": "system", "content": f"뉴스 데이터:\n\n{news_context}"},
                ] + [{"role": m["role"], "content": m["content"]} for m in st.session_state.news_messages]

                try:
                    client = OpenAI(api_key=openai_api_key)
                    with news_chat_box:
                        with st.chat_message("assistant"):
                            placeholder = st.empty()
                            full = ""
                            stream = client.chat.completions.create(
                                model="gpt-4o-mini", messages=api_messages,
                                stream=True, max_tokens=1000,
                            )
                            for chunk in stream:
                                full += chunk.choices[0].delta.content or ""
                                placeholder.markdown(full + "▌")
                            placeholder.markdown(full)
                    st.session_state.news_messages.append({"role": "assistant", "content": full})
                except Exception as e:
                    st.error(f"API 오류: {e}")

            if st.session_state.get("news_messages"):
                if st.button("대화 초기화", key="clear_news"):
                    st.session_state.news_messages = []
                    st.rerun()

st.divider()

# ── AI 챗봇 (주식 + PDF) ────────────────────────────────────────────────────────
st.subheader("🤖 AI 주식 분석 챗봇")

if not openai_api_key:
    st.info("사이드바에 OpenAI API 키를 입력하면 챗봇을 사용할 수 있습니다.")
else:
    def build_stock_context(sdata: dict, names: list) -> str:
        lines = [f"오늘 날짜: {datetime.now().strftime('%Y-%m-%d')}", ""]
        for name in names:
            hist = sdata[name]["history"]
            if hist.empty:
                lines.append(f"[{name}] 데이터 없음"); continue
            close = hist["Close"]
            current = close.iloc[-1]
            prev = close.iloc[-2] if len(close) > 1 else current
            lines.append(f"[{name}]")
            lines.append(f"  현재가: {current:,.0f}원")
            lines.append(f"  전일 대비: {(current-prev)/prev*100:+.2f}%")
            lines.append(f"  기간 최고가: {close.max():,.0f}원")
            lines.append(f"  기간 최저가: {close.min():,.0f}원")
            if len(close) >= 20:
                lines.append(f"  20일 이동평균: {close.rolling(20).mean().iloc[-1]:,.0f}원")
            lines.append("")
        return "\n".join(lines)

    def extract_pdf_text(file) -> str:
        reader = PyPDF2.PdfReader(io.BytesIO(file.read()))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)

    def stream_response(client, messages: list) -> str:
        stream = client.chat.completions.create(
            model="gpt-4o-mini", messages=messages, stream=True, max_tokens=1500,
        )
        placeholder = st.empty()
        full = ""
        for chunk in stream:
            full += chunk.choices[0].delta.content or ""
            placeholder.markdown(full + "▌")
        placeholder.markdown(full)
        return full

    tab_stock, tab_pdf = st.tabs(["📊 주식 데이터 기반 질문", "📄 PDF 문서 기반 질문"])

    with tab_stock:
        st.caption("선택된 종목의 시세 데이터를 기반으로 질문하세요.")
        STOCK_SYSTEM_PROMPT = """당신은 전문 주식 분석가입니다.
사용자가 제공한 국내 주식 데이터를 바탕으로 질문에 답변하세요.
수치 데이터를 인용하며 구체적으로 답변하고, 투자 결정은 최종적으로 사용자의 판단임을 항상 염두에 두세요.
한국어로 답변하세요."""

        if "stock_messages" not in st.session_state:
            st.session_state.stock_messages = []

        chat_container = st.container(height=420)
        with chat_container:
            if not st.session_state.stock_messages:
                st.markdown("**질문 예시**")
                for ex in ["현재 가장 많이 오른 종목은 어디인가요?",
                           "삼성전자의 현재 추세를 분석해주세요.",
                           "20일 이동평균 대비 저평가된 종목이 있나요?"]:
                    st.markdown(f"- {ex}")
            for msg in st.session_state.stock_messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

        if prompt := st.chat_input("주식 데이터에 대해 질문하세요...", key="stock_input"):
            st.session_state.stock_messages.append({"role": "user", "content": prompt})
            with chat_container:
                with st.chat_message("user"):
                    st.markdown(prompt)
            api_messages = [
                {"role": "system", "content": STOCK_SYSTEM_PROMPT},
                {"role": "system", "content": f"현재 주식 데이터:\n\n{build_stock_context(stock_data, selected_names)}"},
            ] + [{"role": m["role"], "content": m["content"]} for m in st.session_state.stock_messages]
            try:
                client = OpenAI(api_key=openai_api_key)
                with chat_container:
                    with st.chat_message("assistant"):
                        reply = stream_response(client, api_messages)
                st.session_state.stock_messages.append({"role": "assistant", "content": reply})
            except Exception as e:
                st.error(f"API 오류: {e}")

        if st.session_state.stock_messages:
            if st.button("대화 초기화", key="clear_stock"):
                st.session_state.stock_messages = []
                st.rerun()

    with tab_pdf:
        st.caption("PDF를 업로드하면 문서 내용을 기반으로 질문에 답변합니다.")
        uploaded_file = st.file_uploader("PDF 파일 업로드", type="pdf", key="pdf_upload")

        if uploaded_file:
            file_key = f"{uploaded_file.name}_{uploaded_file.size}"
            if st.session_state.get("pdf_file_key") != file_key:
                with st.spinner("PDF 텍스트 추출 중..."):
                    st.session_state.pdf_text = extract_pdf_text(uploaded_file)
                    st.session_state.pdf_file_key = file_key
                    st.session_state.pdf_messages = []

            pdf_text = st.session_state.pdf_text
            MAX_CHARS = 15000
            truncated = len(pdf_text) > MAX_CHARS
            pdf_context = pdf_text[:MAX_CHARS]

            col1, col2 = st.columns([3, 1])
            with col1:
                st.success(f"**{uploaded_file.name}** 업로드 완료 ({len(pdf_text):,}자 추출)")
            with col2:
                if truncated:
                    st.warning(f"앞 {MAX_CHARS:,}자만 사용")

            PDF_SYSTEM_PROMPT = f"""당신은 문서 분석 전문가입니다.
아래 PDF 문서 내용을 바탕으로 사용자의 질문에 정확하고 상세하게 답변하세요.
문서에 없는 내용은 추측하지 말고, 근거가 되는 문서 내용을 인용하여 답변하세요.
한국어로 답변하세요.

--- PDF 문서 내용 시작 ---
{pdf_context}
--- PDF 문서 내용 끝 ---"""

            if "pdf_messages" not in st.session_state:
                st.session_state.pdf_messages = []

            pdf_container = st.container(height=420)
            with pdf_container:
                if not st.session_state.pdf_messages:
                    st.markdown("**질문 예시**")
                    for ex in ["이 문서의 핵심 내용을 요약해주세요.",
                               "문서에서 언급된 주요 수치나 통계를 알려주세요.",
                               "문서의 결론은 무엇인가요?"]:
                        st.markdown(f"- {ex}")
                for msg in st.session_state.pdf_messages:
                    with st.chat_message(msg["role"]):
                        st.markdown(msg["content"])

            if prompt := st.chat_input("PDF 내용에 대해 질문하세요...", key="pdf_input"):
                st.session_state.pdf_messages.append({"role": "user", "content": prompt})
                with pdf_container:
                    with st.chat_message("user"):
                        st.markdown(prompt)
                api_messages = [
                    {"role": "system", "content": PDF_SYSTEM_PROMPT},
                ] + [{"role": m["role"], "content": m["content"]} for m in st.session_state.pdf_messages]
                try:
                    client = OpenAI(api_key=openai_api_key)
                    with pdf_container:
                        with st.chat_message("assistant"):
                            reply = stream_response(client, api_messages)
                    st.session_state.pdf_messages.append({"role": "assistant", "content": reply})
                except Exception as e:
                    st.error(f"API 오류: {e}")

            if st.session_state.get("pdf_messages"):
                if st.button("대화 초기화", key="clear_pdf"):
                    st.session_state.pdf_messages = []
                    st.rerun()
        else:
            st.info("PDF 파일을 업로드하면 챗봇이 활성화됩니다.")

st.divider()

# ── 보고서 생성 & 이메일 발송 ──────────────────────────────────────────────────
st.subheader("📋 보고서 생성 및 이메일 발송")
st.caption("선택된 종목의 주가 데이터와 뉴스를 종합한 보고서를 작성하여 이메일로 발송합니다.")

def build_report_data(sdata: dict, names: list, keywords: dict, n_news: int = 5) -> dict:
    report = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "stocks": [], "news": {}}
    for name in names:
        hist = sdata[name]["history"]
        if hist.empty:
            continue
        close = hist["Close"]
        current = close.iloc[-1]
        prev = close.iloc[-2] if len(close) > 1 else current
        ma20 = close.rolling(20).mean().iloc[-1] if len(close) >= 20 else None
        report["stocks"].append({
            "name": name, "current": current,
            "change_pct": (current - prev) / prev * 100,
            "high": close.max(), "low": close.min(),
            "period_return": (current - close.iloc[0]) / close.iloc[0] * 100,
            "ma20": ma20,
        })
        report["news"][name] = fetch_news(name, keywords.get(name, name), n_news)
    return report

def generate_html_report(report: dict, period_label: str, gpt_summary: str = "") -> str:
    stock_rows = ""
    for s in report["stocks"]:
        color = "#c0392b" if s["change_pct"] >= 0 else "#2980b9"
        arrow = "▲" if s["change_pct"] >= 0 else "▼"
        ma20_str = f"{s['ma20']:,.0f}원" if s["ma20"] else "-"
        pr_color = "#c0392b" if s["period_return"] >= 0 else "#2980b9"
        stock_rows += f"""
        <tr>
          <td><b>{s['name']}</b></td>
          <td style="text-align:right">{s['current']:,.0f}원</td>
          <td style="text-align:right;color:{color}">{arrow} {abs(s['change_pct']):.2f}%</td>
          <td style="text-align:right">{s['high']:,.0f}원</td>
          <td style="text-align:right">{s['low']:,.0f}원</td>
          <td style="text-align:right">{ma20_str}</td>
          <td style="text-align:right;color:{pr_color}">{s['period_return']:+.2f}%</td>
        </tr>"""

    news_sections = ""
    for name, items in report["news"].items():
        if not items:
            continue
        rows = "".join(
            f'<li><a href="{it["링크"]}" style="color:#2c3e50">{it["제목"]}</a>'
            f'<span style="color:#7f8c8d;font-size:12px"> — {it["출처"]} {it["게시일"]}</span></li>'
            for it in items
        )
        news_sections += f"<h3 style='margin-top:24px'>{name}</h3><ul>{rows}</ul>"

    summary_block = ""
    if gpt_summary:
        summary_block = f"""
        <h2 style="color:#2c3e50;border-bottom:2px solid #3498db;padding-bottom:6px">🤖 AI 종합 분석</h2>
        <div style="background:#f8f9fa;border-left:4px solid #3498db;padding:16px;border-radius:4px;line-height:1.7">
          {gpt_summary.replace(chr(10), '<br>')}
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8">
<style>
  body{{font-family:'Apple SD Gothic Neo',Arial,sans-serif;max-width:900px;margin:0 auto;padding:24px;color:#2c3e50}}
  h1{{color:#1a252f}} h2{{color:#2c3e50;border-bottom:2px solid #3498db;padding-bottom:6px;margin-top:32px}}
  table{{border-collapse:collapse;width:100%;margin-top:12px}}
  th{{background:#2c3e50;color:#fff;padding:10px 12px;text-align:left}}
  td{{padding:9px 12px;border-bottom:1px solid #ecf0f1}}
  tr:hover td{{background:#f8f9fa}}
  ul{{line-height:2}} li{{margin-bottom:4px}}
</style></head><body>
<h1>📈 국내 주식 시황 보고서</h1>
<p>생성일시: <b>{report['generated_at']}</b> &nbsp;|&nbsp; 조회기간: <b>{period_label}</b> &nbsp;|&nbsp; 종목 수: <b>{len(report['stocks'])}개</b></p>
<h2>📊 종목별 주가 현황</h2>
<table>
  <tr><th>종목</th><th>현재가</th><th>전일대비</th><th>기간최고</th><th>기간최저</th><th>MA20</th><th>기간수익률</th></tr>
  {stock_rows}
</table>
{summary_block}
<h2>📰 최신 뉴스</h2>
{news_sections}
<hr style="margin-top:40px;border:none;border-top:1px solid #ecf0f1">
<p style="color:#95a5a6;font-size:12px">본 보고서는 자동 생성된 참고 자료이며, 투자 결정의 최종 책임은 투자자 본인에게 있습니다.</p>
</body></html>"""

def send_email(sender: str, app_pw: str, recipient: str, subject: str, html_body: str):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx) as server:
        server.login(sender, app_pw)
        server.sendmail(sender, recipient, msg.as_string())

rep_col1, rep_col2 = st.columns([1, 1], gap="large")
with rep_col1:
    st.markdown("#### 보고서 설정")
    report_recipient  = st.text_input("수신 이메일 주소", placeholder="recipient@example.com")
    report_subject    = st.text_input("메일 제목", value=f"[주식 보고서] {datetime.now().strftime('%Y-%m-%d')} 시황")
    report_news_count = st.slider("종목당 뉴스 수", 3, 10, 5, key="report_news_count")
    use_gpt_summary   = st.checkbox("AI 종합 분석 포함 (OpenAI API 필요)", value=True)
    generate_btn = st.button("📋 보고서 미리보기", use_container_width=True)
    send_btn     = st.button("📧 이메일 발송", type="primary", use_container_width=True)

with rep_col2:
    st.markdown("#### 보고서 미리보기")
    preview_placeholder = st.empty()

if generate_btn or send_btn:
    missing = []
    if send_btn and not smtp_sender:        missing.append("사이드바에 발신 Gmail 주소를 입력해주세요.")
    if send_btn and not smtp_app_password:  missing.append("사이드바에 앱 비밀번호를 입력해주세요.")
    if send_btn and not report_recipient:   missing.append("수신 이메일 주소를 입력해주세요.")
    for m in missing:
        st.warning(m)

    if not missing:
        with st.spinner("보고서 데이터 수집 중..."):
            report_data = build_report_data(stock_data, selected_names, STOCK_KEYWORDS, report_news_count)

        gpt_summary = ""
        if use_gpt_summary and openai_api_key:
            with st.spinner("AI 분석 생성 중..."):
                stock_lines = [
                    f"{s['name']}: 현재가 {s['current']:,.0f}원, 전일대비 {s['change_pct']:+.2f}%, 기간수익률 {s['period_return']:+.2f}%"
                    for s in report_data["stocks"]
                ]
                news_lines = [
                    f"{name}: {' / '.join(it['제목'] for it in items[:3])}"
                    for name, items in report_data["news"].items() if items
                ]
                summary_prompt = f"""다음 주식 데이터와 뉴스 헤드라인을 바탕으로 오늘의 시황을 종합 분석해주세요.
핵심 포인트, 주목할 종목, 리스크 요인을 구분하여 3~5 단락으로 작성하세요.

[주가 데이터]
{chr(10).join(stock_lines)}

[최신 뉴스 헤드라인]
{chr(10).join(news_lines)}

한국어로 작성하세요."""
                try:
                    client = OpenAI(api_key=openai_api_key)
                    resp = client.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=[{"role": "user", "content": summary_prompt}],
                        max_tokens=800,
                    )
                    gpt_summary = resp.choices[0].message.content
                except Exception as e:
                    st.warning(f"AI 분석 생성 실패 (보고서는 계속 생성됩니다): {e}")

        html_report = generate_html_report(report_data, selected_period_label, gpt_summary)
        st.session_state["last_report_html"]    = html_report
        st.session_state["last_report_subject"] = report_subject

        with preview_placeholder.container():
            st.components.v1.html(html_report, height=500, scrolling=True)

        if send_btn:
            with st.spinner("이메일 발송 중..."):
                try:
                    send_email(smtp_sender, smtp_app_password, report_recipient, report_subject, html_report)
                    st.success(f"✅ **{report_recipient}** 으로 보고서를 발송했습니다!")
                except smtplib.SMTPAuthenticationError:
                    st.error("인증 실패: Gmail 주소와 앱 비밀번호를 다시 확인해주세요.")
                except Exception as e:
                    st.error(f"발송 실패: {e}")

elif "last_report_html" in st.session_state:
    with preview_placeholder.container():
        st.components.v1.html(st.session_state["last_report_html"], height=500, scrolling=True)

st.caption(f"마지막 업데이트: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | 데이터 출처: Yahoo Finance")
