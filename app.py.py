import ssl
import os
import certifi
import random
import requests
import json
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as tkr
import instaloader
import time
from datetime import datetime, timedelta
import streamlit as st
import io

# [보안망 해결] 최상단 필수 설정
os.environ['SSL_CERT_FILE'] = certifi.where()
ssl._create_default_https_context = ssl._create_unverified_context
os.environ['WDM_SSL_VERIFY'] = '0'

# ==========================================
# 설정 파일 경로
CONFIG_FILE = "api_config.json"
DB_FILE = "follower_data.csv"
# ==========================================

# --- 페이지 기본 설정 ---
st.set_page_config(page_title="AI Smart Instagram Insight", page_icon="📊", layout="wide")

# 한글 폰트 설정 (Windows 기준, Mac은 'AppleGothic' 등으로 변경 필요)
plt.rc('font', family='Malgun Gothic')
plt.rcParams['axes.unicode_minus'] = False

COLORS = {
    "bg_main": "#1e1e2f",     
    "accent": "#e14eca",      # 핑크색
    "growth_text": "#00f2c3", # 민트색
    "bar_color": "#7c8295",   # 막대 색상
    "muted_text": "#b0b8c8",  # 증감률 텍스트 색상
}

METRICS = [
    ("팔로워", "Followers"),
    ("방문자", "Visitors"),
    ("피드 조회수", "Feed_Views"),
    ("좋아요", "Likes"),
    ("댓글", "Comments"),
    ("공유", "Shares")
]

# --- 세션 상태 및 초기화 ---
if 'loader' not in st.session_state:
    st.session_state.loader = instaloader.Instaloader()
    st.session_state.loader.context.user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36'

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"token": "", "ig_id": "", "csr_id": "cowaykr.csr"}

def save_config(token, ig_id, csr_id):
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump({"token": token, "ig_id": ig_id, "csr_id": csr_id}, f)
    st.sidebar.success("설정이 저장되었습니다.")

def init_db():
    if os.path.exists(DB_FILE):
        df = pd.read_csv(DB_FILE)
        updated = False
        for _, col in METRICS:
            if col not in df.columns:
                df[col] = 0
                updated = True
        if updated:
            df.to_csv(DB_FILE, index=False, encoding='utf-8-sig')
    else:
        df = pd.DataFrame(columns=['Date'] + [m[1] for m in METRICS])
        df.to_csv(DB_FILE, index=False, encoding='utf-8-sig')

init_db()
config_data = load_config()

# ==========================================
# 1. 사이드바 (메뉴 및 설정)
# ==========================================
with st.sidebar:
    st.title("✨ INSTA PRO")
    menu = st.radio("메뉴 이동", ["📊 인스타그램 현황", "🔍 유령계정 판별"])
    
    st.divider()
    
    st.subheader("⚙️ 시스템 설정")
    config_tab1, config_tab2 = st.tabs(["Meta API 설정", "인스타 연동"])
    
    with config_tab1:
        token_input = st.text_input("액세스 토큰 (Token)", value=config_data.get("token", ""), type="password")
        ig_id_input = st.text_input("인스타 계정 ID", value=config_data.get("ig_id", ""))
        csr_id_input = st.text_input("타겟 계정 (예: cowaykr.csr)", value=config_data.get("csr_id", "cowaykr.csr"))
        if st.button("설정 저장", use_container_width=True):
            save_config(token_input, ig_id_input, csr_id_input)
            
    with config_tab2:
        ig_login_id = st.text_input("인스타 아이디")
        ig_login_pw = st.text_input("비밀번호", type="password")
        if st.button("로그인 연동", use_container_width=True):
            if not ig_login_id or not ig_login_pw:
                st.warning("아이디와 비밀번호를 입력해주세요.")
            else:
                try:
                    with st.spinner("연동 중입니다..."):
                        st.session_state.loader.login(ig_login_id, ig_login_pw)
                    st.success(f"'{ig_login_id}' 계정 연동 완료!")
                except Exception as e:
                    st.error(f"로그인 실패: {e}")

# ==========================================
# 공통 함수 모음 (기존 로직 100% 유지)
# ==========================================
def fetch_profile_info(tid, token, ig_id):
    if not token or not ig_id:
        return None, None
    try:
        url = f"https://graph.facebook.com/v18.0/{ig_id}?fields=business_discovery.username({tid}){{followers_count,media_count}}&access_token={token}"
        res = requests.get(url).json()
        if 'error' in res:
            return None, None
        target_data = res.get('business_discovery', {})
        return target_data.get('followers_count', 0), target_data.get('media_count', 0)
    except:
        return None, None

def auto_collect_data():
    token = token_input.strip()
    ig_id = ig_id_input.strip()
    
    if not token or not ig_id:
        st.error("좌측 사이드바에서 Meta API 설정을 완료해주세요.")
        return

    with st.spinner("API 6대 지표 자동 수집 중..."):
        try:
            now = datetime.now()
            month = now.strftime("%Y-%m")
            first_day_of_month = datetime(now.year, now.month, 1)
            limit_30_days_ago = int((now - timedelta(days=29, hours=23)).timestamp())
            since = max(int(first_day_of_month.timestamp()), limit_30_days_ago)
            until = int(now.timestamp())
            
            # 1. 팔로워
            url_profile = f"https://graph.facebook.com/v18.0/{ig_id}?fields=followers_count&access_token={token}"
            res_profile = requests.get(url_profile).json()
            if 'error' in res_profile: raise Exception(res_profile['error']['message'])
            followers = res_profile.get('followers_count', 0)
            
            # 2. 방문자 및 도달수
            visitors = 0
            feed_views = 0
            MAX_API_DURATION = 2592000 
            
            if until - since > MAX_API_DURATION:
                split_time = since + MAX_API_DURATION
                time_periods = [(since, split_time), (split_time, until)]
            else:
                time_periods = [(since, until)]
                
            for s, u in time_periods:
                url_visitors = f"https://graph.facebook.com/v18.0/{ig_id}/insights?metric=profile_views&period=day&since={s}&until={u}&metric_type=total_value&access_token={token}"
                res_visitors = requests.get(url_visitors).json()
                if 'error' not in res_visitors and 'data' in res_visitors:
                    for item in res_visitors['data']:
                        if item['name'] == 'profile_views':
                            visitors += item.get('total_value', {}).get('value', 0)

                url_reach = f"https://graph.facebook.com/v18.0/{ig_id}/insights?metric=reach&period=day&since={s}&until={u}&access_token={token}"
                res_reach = requests.get(url_reach).json()
                if 'error' not in res_reach and 'data' in res_reach:
                    for item in res_reach['data']:
                        if item['name'] == 'reach': 
                            feed_views += sum(v.get('value', 0) for v in item.get('values', []))

            # 3. 미디어
            url_media = f"https://graph.facebook.com/v18.0/{ig_id}/media?fields=timestamp,like_count,comments_count,id&limit=50&access_token={token}"
            res_media = requests.get(url_media).json()
            likes = 0; comments = 0; shares = 0
            
            if 'data' in res_media:
                for m in res_media['data']:
                    m_date = m['timestamp'][:7] 
                    if m_date == month: 
                        likes += m.get('like_count', 0)
                        comments += m.get('comments_count', 0)
                        m_id = m['id']
                        url_m_in = f"https://graph.facebook.com/v18.0/{m_id}/insights?metric=shares&access_token={token}"
                        try:
                            m_res = requests.get(url_m_in).json()
                            shares += m_res['data'][0]['values'][0]['value']
                        except: pass

            # 4. 저장 로직
            df = pd.read_csv(DB_FILE)
            df['Date'] = df['Date'].astype(str).str.replace('.', '-', regex=False).str.strip()
            df = df.sort_values('Date').reset_index(drop=True)
            
            prev_data = df[df['Date'] < month]
            if not prev_data.empty:
                last_row = prev_data.iloc[-1]
                cum_visitors = last_row['Visitors'] + visitors
                cum_feed_views = last_row['Feed_Views'] + feed_views
                cum_likes = last_row['Likes'] + likes
                cum_comments = last_row['Comments'] + comments
                cum_shares = last_row['Shares'] + shares
            else:
                cum_visitors = visitors; cum_feed_views = feed_views
                cum_likes = likes; cum_comments = comments; cum_shares = shares

            new_data = {
                'Date': month, 'Followers': followers, 'Visitors': cum_visitors,
                'Feed_Views': cum_feed_views, 'Likes': cum_likes, 'Comments': cum_comments, 'Shares': cum_shares
            }

            if month in df['Date'].values:
                for key, val in new_data.items():
                    if key != 'Date': df.loc[df['Date'] == month, key] = val
            else: 
                df = pd.concat([df, pd.DataFrame([new_data])], ignore_index=True)
                
            df.to_csv(DB_FILE, index=False, encoding='utf-8-sig')
            
            st.success(f"[{month}] API 수집 완료!\n팔로워: {followers:,} | 방문자: {visitors:,} | 피드조회수: {feed_views:,}")
            st.rerun() # 화면 새로고침
            
        except Exception as e: 
            st.error(f"데이터 수집 중 오류: {e}")

def fmt_num(val):
    if abs(val) >= 10000:
        formatted = f"{val/10000:.1f}만"
        return formatted.replace(".0만", "만")
    return f"{int(val):,}"

# ==========================================
# 페이지 1: 인스타그램 현황 분석
# ==========================================
if menu == "📊 인스타그램 현황":
    st.header("📊 사회공헌 계정 인스타그램 현황 분석")
    
    # 상단 요약 카드
    followers_count, media_count = fetch_profile_info(csr_id_input, token_input, ig_id_input)
    
    col1, col2, col3 = st.columns([1, 1, 1])
    with col1:
        st.info(f"📌 타겟 계정: **{csr_id_input}**")
    with col2:
        st.metric("현재 게시물 수", f"{media_count:,} 개" if media_count is not None else "조회 불가")
    with col3:
        st.metric("현재 팔로워 수", f"{followers_count:,} 명" if followers_count is not None else "조회 불가")

    st.divider()

    # 데이터 업/다운로드 및 수집 액션바
    df = pd.read_csv(DB_FILE).sort_values('Date')
    dates = [d.replace('-', '.') for d in df['Date'].tolist()] if not df.empty else ["데이터 없음"]
    
    action_col1, action_col2, action_col3, action_col4 = st.columns([2, 1.5, 1, 1])
    
    with action_col1:
        if dates[0] != "데이터 없음":
            start_date, end_date = st.select_slider("📅 조회 기간", options=dates, value=(dates[0], dates[-1]))
        else:
            start_date, end_date = "없음", "없음"
            st.write("조회할 기간이 없습니다.")
            
    with action_col2:
        st.write("") # 간격 맞춤
        if st.button("🔄 API 6대 지표 자동수집", type="primary", use_container_width=True):
            auto_collect_data()

    with action_col3:
        # 엑셀 업로드 로직
        uploaded_file = st.file_uploader("📥 엑셀 데이터 업로드", type=['xlsx', 'xls'], label_visibility="collapsed")
        if uploaded_file is not None:
            try:
                df_raw = pd.read_excel(uploaded_file, header=None)
                records = []
                for idx, row in df_raw.iterrows():
                    date_val = str(row[0]).strip()
                    if len(date_val) >= 6 and date_val[:4].isdigit() and (date_val[4] in ['.', '-']):
                        year = date_val[:4]; month = date_val[5:7].zfill(2)
                        date_str = f"{year}-{month}"
                        def parse_val(v):
                            try:
                                if pd.isna(v) or str(v).strip() in ['-', '']: return 0
                                return int(float(str(v).replace(',', '')))
                            except: return 0
                        records.append({
                            'Date': date_str, 'Followers': parse_val(row[1]), 'Visitors': parse_val(row[3]),
                            'Feed_Views': parse_val(row[5]), 'Likes': parse_val(row[7]), 'Comments': parse_val(row[9]), 'Shares': parse_val(row[11])
                        })
                if records:
                    new_df = pd.DataFrame(records)
                    old_df = pd.read_csv(DB_FILE)
                    merged_df = pd.concat([old_df[~old_df['Date'].isin(new_df['Date'])], new_df])
                    merged_df.sort_values('Date').to_csv(DB_FILE, index=False, encoding='utf-8-sig')
                    st.success("데이터 병합 완료!")
                    time.sleep(1)
                    st.rerun()
            except Exception as e: st.error(f"오류: {e}")

    with action_col4:
        # 엑셀 다운로드 로직
        if dates[0] != "데이터 없음":
            export_df = pd.DataFrame()
            export_df['조회월'] = df['Date'].apply(lambda x: x.replace('-', '.'))
            for k_name, e_name in METRICS:
                export_df[f'누적 {k_name}'] = df[e_name]
                export_df[f'당월 {k_name}'] = df[e_name] - df[e_name].shift(1).fillna(df[e_name])
            
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                export_df.to_excel(writer, index=False, sheet_name='Sheet1')
            processed_data = output.getvalue()
            
            st.download_button(label="📤 엑셀 다운로드", data=processed_data, file_name=f"인스타현황_{datetime.now().strftime('%Y%m%d')}.xlsx", mime="application/vnd.ms-excel", use_container_width=True)

    # 탭별 그래프 렌더링
    st.markdown("### 📈 지표별 상세 분석")
    tabs = st.tabs([m[0] for m in METRICS])
    
    for i, tab in enumerate(tabs):
        with tab:
            target_metric_name = METRICS[i][0]
            target_col = METRICS[i][1]
            
            if df.empty:
                st.info("수집된 데이터가 없습니다.")
                continue

            # 기간 필터 적용
            start_val = start_date.replace('.', '-')
            end_val = end_date.replace('.', '-')
            filtered_df = df[(df['Date'] >= start_val) & (df['Date'] <= end_val)].copy()
            
            if filtered_df.empty:
                st.warning("해당 기간에 데이터가 없습니다.")
                continue
            
            filtered_df['Prev'] = filtered_df[target_col].shift(1).fillna(0)
            filtered_df['Monthly_Increase'] = filtered_df[target_col] - filtered_df['Prev']
            first_idx = filtered_df.index[0]
            filtered_df.at[first_idx, 'Monthly_Increase'] = filtered_df.at[first_idx, target_col]
            filtered_df['Prev_Increase'] = filtered_df['Monthly_Increase'].shift(1).fillna(0)

            display_dates = [d.replace('-', '.') for d in filtered_df['Date']]
            y_cum = filtered_df[target_col].tolist()
            y_mon = filtered_df['Monthly_Increase'].tolist()
            diff_mon = (filtered_df['Monthly_Increase'] - filtered_df['Prev_Increase']).tolist()
            rate_mon = ((filtered_df['Monthly_Increase'] - filtered_df['Prev_Increase']) / filtered_df['Prev_Increase'] * 100).replace([float('inf'), -float('inf')], [100.0, -100.0]).fillna(0).tolist()

            # --- 1. 표(Table) ---
            st.markdown("##### 📊 데이터 표")
            table_data = pd.DataFrame({
                "항목": [f"누적 {target_metric_name}", f"당월 {target_metric_name}"],
                **{date: [f"{int(c):,}", f"{int(m):,}"] for date, c, m in zip(display_dates, y_cum, y_mon)}
            })
            st.dataframe(table_data, use_container_width=True, hide_index=True)

            # --- 2. 누적 그래프 ---
            st.markdown("##### 📈 누적 기준 그래프")
            fig_cum, ax_cum = plt.subplots(figsize=(12, 3), facecolor=COLORS["bg_main"])
            ax_cum.set_facecolor(COLORS["bg_main"])
            max_y_cum = max(y_cum) if len(y_cum) > 0 else 10
            ax_cum.set_ylim(0, max_y_cum * 1.3)
            ax_cum.yaxis.set_major_formatter(tkr.FuncFormatter(lambda x, p: fmt_num(x)))
            ax_cum.tick_params(colors='white', labelsize=10)
            
            ax_cum.plot(display_dates, y_cum, marker='o', color=COLORS["accent"], linewidth=3, markersize=8)
            ax_cum.fill_between(display_dates, y_cum, color=COLORS["accent"], alpha=0.15)
            
            for j in range(len(y_cum)):
                ax_cum.annotate(fmt_num(y_cum[j]), (j, y_cum[j]), xytext=(0, 10), textcoords='offset points', ha='center', color='white', weight='bold', fontsize=11)
                
            ax_cum.spines['top'].set_visible(False); ax_cum.spines['right'].set_visible(False); ax_cum.spines['bottom'].set_color('gray'); ax_cum.spines['left'].set_color('gray')
            ax_cum.grid(axis='y', linestyle='-', alpha=0.2, color='gray')
            fig_cum.tight_layout()
            st.pyplot(fig_cum)

            # --- 3. 당월 그래프 ---
            st.markdown("##### 📊 당월 기준 그래프")
            fig_mon, ax_mon = plt.subplots(figsize=(12, 3), facecolor=COLORS["bg_main"])
            ax_mon.set_facecolor(COLORS["bg_main"])
            max_y_mon_abs = max([abs(y) for y in y_mon]) if len(y_mon) > 0 else 10
            min_y_mon = min(y_mon) if len(y_mon) > 0 else 0
            lower_bound = min_y_mon * 1.3 if min_y_mon < 0 else 0
            ax_mon.set_ylim(lower_bound, max_y_mon_abs * 1.3)
            ax_mon.yaxis.set_major_formatter(tkr.FuncFormatter(lambda x, p: fmt_num(x)))
            ax_mon.tick_params(colors='white', labelsize=10)
            
            ax_mon.bar(display_dates, y_mon, color=COLORS["bar_color"], width=0.4, alpha=0.9)
            ax_mon.plot(display_dates, y_mon, marker='o', color=COLORS["accent"], linestyle='--', linewidth=1.5, markersize=5, zorder=1)
            
            for j in range(len(y_mon)):
                ax_mon.annotate(fmt_num(y_mon[j]), (j, y_mon[j]), xytext=(0, 10), textcoords='offset points', ha='center', color='white', weight='bold', fontsize=11)
                if j > 0:
                    diff, rate = diff_mon[j], rate_mon[j]
                    sign = "+" if diff > 0 else ("-" if diff < 0 else "")
                    growth_text = f"{sign}{fmt_num(abs(diff))}\n({sign}{abs(rate):.0f}%)" if diff != 0 else "0\n(0%)"
                    y_pos = (y_mon[j-1] + y_mon[j]) / 2 / 2
                    if y_pos <= 0: y_pos = max_y_mon_abs * 0.10
                    ax_mon.text(j - 0.5, y_pos, growth_text, color=COLORS["growth_text"], fontsize=9, ha='center', va='center', weight='bold')

            ax_mon.spines['top'].set_visible(False); ax_mon.spines['right'].set_visible(False); ax_mon.spines['bottom'].set_color('gray'); ax_mon.spines['left'].set_color('gray')
            ax_mon.grid(axis='y', linestyle='-', alpha=0.2, color='gray')
            fig_mon.tight_layout()
            st.pyplot(fig_mon)

# ==========================================
# 페이지 2: 유령계정 판별
# ==========================================
elif menu == "🔍 유령계정 판별":
    st.header("🔍 실시간 유령계정 분석")
    st.info("""
    **※ 판별 기준 (아래의 조건 1개 이상 해당시 유령계정)**
    ① 팔로잉 1,000명 이상 & 팔로워 대비 10배 이상
    ② 최근 6개월 내 게시물 3개 미만 또는 전체 게시물 10개 미만
    ③ 최근 10개 게시물 중 이벤트 태그(#이벤트, #경품 등) 5개 이상
    ④ 프로필 이미지 또는 자기소개 미기재
    """)
    
    col1, col2 = st.columns([1, 1])
    with col1:
        st.write("📝 분석할 아이디 입력 (엔터로 구분)")
        ghost_input = st.text_area("아이디 목록", height=150, label_visibility="collapsed")
    with col2:
        st.write("📥 엑셀(목록) 파일로 불러오기")
        uploaded_ghost = st.file_uploader("파일 선택", type=['xlsx', 'xls'], label_visibility="collapsed")
        if uploaded_ghost:
            df_g = pd.read_excel(uploaded_ghost)
            loaded_ids = "\n".join(df_g.iloc[:, 0].dropna().astype(str).tolist())
            st.text_area("불러온 데이터 미리보기", value=loaded_ids, height=60, disabled=True)
            if st.button("목록에 추가하기"):
                ghost_input = loaded_ids

    if st.button("🚀 실시간 분석 시작", type="primary", use_container_width=True):
        ids = [i.strip() for i in ghost_input.split('\n') if i.strip()]
        
        if not ids:
            st.warning("분석할 아이디를 입력해주세요.")
        else:
            progress_bar = st.progress(0)
            status_text = st.empty()
            result_placeholder = st.empty()
            
            results_list = []
            event_tags = ['이벤트', '경품', '이벤트공유', '이벤트참여', '체험단']
            six_months_ago = datetime.now() - timedelta(days=180)
            
            for idx, uid in enumerate(ids):
                status_text.text(f"분석 진행 중... ({idx+1}/{len(ids)}) : {uid}")
                try:
                    p = instaloader.Profile.from_username(st.session_state.loader.context, uid)
                    followers, followees, mediacount = p.followers, p.followees, p.mediacount
                    
                    c1 = False
                    if followees >= 1000 and (followers == 0 or (followees / followers) >= 10):
                        c1 = True; msg1 = "① O (팔로잉 과다)"
                    else: msg1 = "① X"

                    recent_posts_count = event_tag_count = total_checked = 0
                    if mediacount > 0:
                        try:
                            for post in p.get_posts():
                                total_checked += 1
                                if post.date >= six_months_ago: recent_posts_count += 1
                                if post.caption_hashtags and any(t in post.caption_hashtags for t in event_tags): event_tag_count += 1
                                if total_checked >= 10: break
                        except: pass

                    c2 = (mediacount < 10) or (recent_posts_count < 3)
                    msg2 = "② O (활동 저조)" if c2 else "② X"

                    c3 = event_tag_count >= 5
                    msg3 = "③ O (이벤트 계정)" if c3 else "③ X"

                    has_bio = bool(p.biography and p.biography.strip())
                    is_default_pic = '11906329_960233084033694_1067252272_a' in p.profile_pic_url
                    c4 = (not has_bio) or is_default_pic
                    msg4 = "④ O (프로필 미흡)" if c4 else "④ X"

                    score = sum([c1, c2, c3, c4])
                    is_ghost = "🚨 유령계정" if score >= 1 else "✅ 정상"
                    
                    results_list.append({
                        "ID": uid,
                        "게시물": f"{mediacount:,}",
                        "팔로워": f"{followers:,}",
                        "팔로잉": f"{followees:,}",
                        "최종 판결": is_ghost,
                        "상세 사유": f"{msg1} / {msg2} / {msg3} / {msg4}"
                    })
                    
                except Exception as e:
                    results_list.append({
                        "ID": uid, "게시물": "-", "팔로워": "-", "팔로잉": "-", 
                        "최종 판결": "❓ 조회 불가", "상세 사유": f"에러: {e}"
                    })
                
                # 데이터 프레임 실시간 업데이트
                result_placeholder.dataframe(pd.DataFrame(results_list), use_container_width=True)
                progress_bar.progress((idx + 1) / len(ids))
                
                if idx < len(ids) - 1:
                    time.sleep(random.uniform(3.5, 6.5)) # 인스타 차단 방지 휴식
                    
            status_text.success("🎉 모든 분석이 완료되었습니다!")