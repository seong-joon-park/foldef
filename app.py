import streamlit as st
import json
import requests
from openai import OpenAI
from pypdf import PdfReader
from datetime import datetime

# ==========================================
# 환경 설정 및 연결 정보
# ==========================================
# Supabase 연결 정보 secrets.toml에서 읽기
SUPABASE_URL = st.secrets["SUPABASE_URL"]
SUPABASE_KEY = st.secrets["SUPABASE_KEY"]
SUPABASE_MEMOS_ENDPOINT = f"{SUPABASE_URL}/rest/v1/memos"
SUPABASE_TUTOR_ENDPOINT = f"{SUPABASE_URL}/rest/v1/tutor_sessions"

headers = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json"
}

# API 키 입력 
client = OpenAI(api_key=st.secrets["OPENAI_API_KEY"])

# ==========================================
# Supabase Helper Functions
# ==========================================
def insert_tutor_session(summary, quiz):
    """새로운 튜터 세션을 생성하고 DB에 저장합니다."""
    data = {
        "summary": summary,
        "quiz": quiz,
        "chat_history": []
    }
    # 데이터 추가 후 생성된 row 정보를 반환받기 위해 Prefer 헤더 추가
    post_headers = headers.copy()
    post_headers["Prefer"] = "return=representation"
    
    resp = requests.post(SUPABASE_TUTOR_ENDPOINT, headers=post_headers, json=data)
    resp.raise_for_status()
    return resp.json()[0]

def fetch_tutor_sessions_list():
    """튜터 세션 목록을 최신순으로 가져옵니다."""
    resp = requests.get(f"{SUPABASE_TUTOR_ENDPOINT}?select=id,created_at,summary&order=created_at.desc", headers=headers)
    if resp.status_code == 200:
        return resp.json()
    return []

def fetch_tutor_session(session_id):
    """특정 세션의 상세 정보를 가져옵니다."""
    resp = requests.get(f"{SUPABASE_TUTOR_ENDPOINT}?id=eq.{session_id}", headers=headers)
    if resp.status_code == 200:
        arr = resp.json()
        if arr:
            return arr[0]
    return None

def patch_tutor_chat(session_id, chat_history):
    """특정 세션의 채팅 기록을 업데이트합니다."""
    data = {"chat_history": chat_history}
    resp = requests.patch(f"{SUPABASE_TUTOR_ENDPOINT}?id=eq.{session_id}", headers=headers, json=data)
    return resp.status_code in [200, 204]

def fetch_memos_from_supabase():
    resp = requests.get(SUPABASE_MEMOS_ENDPOINT, headers=headers)
    if resp.status_code == 200:
        return resp.json()
    return []

def insert_memo_to_supabase(content):
    data = {"content": content}
    post_headers = headers.copy()
    post_headers["Prefer"] = "return=representation"
    resp = requests.post(SUPABASE_MEMOS_ENDPOINT, headers=post_headers, json=data)
    return resp.status_code in [200, 201, 204]

def delete_memo_from_supabase(memo_id):
    resp = requests.delete(f"{SUPABASE_MEMOS_ENDPOINT}?id=eq.{memo_id}", headers=headers)
    return resp.status_code == 204


# ==========================================
# UI 렌더링 및 메인 로직
# ==========================================
if "memos" not in st.session_state:
    st.session_state.memos = []

st.sidebar.title("📌 메인 메뉴")
st.sidebar.write("원하는 기능을 선택하세요:")
menu = st.sidebar.radio("", ["메모", "PDF 업로드", "나만의 AI 튜터"], label_visibility="collapsed")

# ------------------------------------------
# 1. '메모' 탭
# ------------------------------------------
if menu == "메모":
    st.title("📝 스마트 메모장")
    st.write("메모를 저장하면 AI가 핵심 키워드를 자동으로 추출해 줍니다.")

    search_query = st.text_input("🔍 메모 검색 (본문 내용으로 검색)", placeholder="검색어를 입력하세요...")

    st.markdown("---")
    st.subheader("✍️ 새 메모 작성")
    tag = st.selectbox("카테고리 선택", ["일반 📝", "중요 ⭐️", "아이디어 💡", "PDF 요약 📄"], key="memo_tag")
    title = st.text_input("메모 제목을 입력하세요:", placeholder="제목을 입력하세요...", key="memo_title")
    content = st.text_area("메모 본문 내용을 입력하세요:", placeholder="여기에 메모 본문을 작성하세요...", height=150, key="memo_content")
    
    if st.button("저장"):
        if not title or not content:
            st.error("제목과 본문을 모두 입력해주세요!")
        else:
            fulltext = f"[{tag}] {title}\n{content}"
            if insert_memo_to_supabase(fulltext):
                st.success("메모가 성공적으로 저장되었습니다! 새로고침하면 목록이 바로 반영됩니다.")
            else:
                st.error("메모 저장 실패! 다시 시도해 주세요.")

    st.markdown("---")
    st.subheader("📋 저장된 메모 목록")
    
    memos = fetch_memos_from_supabase()
    filtered_memos = [m for m in memos if not search_query or search_query.lower() in (m.get('content', '') or '').lower()]

    col1, col2 = st.columns(2)
    col1.metric("표시된 메모 개수", f"{len(filtered_memos)}개")
    total_chars = sum(len(m.get("content", "") or "") for m in filtered_memos)
    col2.metric("표시된 글자 수", f"{total_chars}자")

    for m in filtered_memos:
        content_text = m.get('content', '') or ''
        display_title = content_text.split('\n')[0] if '\n' in content_text else content_text[:30]
        created_at = m.get('created_at', '')[:16].replace('T', ' ')
        with st.expander(f"{display_title} ({created_at})"):
            st.write(content_text)
            if st.button("🗑️ 삭제", key=f"delete_{m['id']}"):
                if delete_memo_from_supabase(m['id']):
                    st.success("삭제 완료! 새로고침하면 목록에 반영됩니다.")
                    st.rerun()
                else:
                    st.error("삭제 실패. 다시 시도해 주세요.")

# ------------------------------------------
# 2. 'PDF 업로드' 탭
# ------------------------------------------
elif menu == "PDF 업로드":
    st.title("📄 PDF 업로드 및 페이지별 미리보기")
    uploaded_pdf = st.file_uploader("PDF 파일 업로드", type=["pdf"], key="pdfonly_pdf_upload")
    
    if uploaded_pdf is not None:
        try:
            with st.spinner("PDF에서 텍스트 추출 중..."):
                reader = PdfReader(uploaded_pdf)
                pdf_texts = [page.extract_text() for page in reader.pages]
            st.success("페이지별 추출 결과")
            
            for i, page_text in enumerate(pdf_texts):
                with st.expander(f"{i+1}페이지", expanded=False):
                    st.write(page_text)
                    
            pdf_full_text = "\n".join([t for t in pdf_texts if t])
            
            if st.button("이 PDF 텍스트를 메모로 저장하기", key="pdfonly_save_pdf_memo"):
                with st.spinner("메모장으로 저장 및 AI 키워드 분석 중..."):
                    try:
                        system_prompt = """
                        당신은 문서를 분석하는 도우미입니다.
                        주어진 텍스트를 읽고 가장 중요한 핵심 키워드 3~5개를 추출하세요.
                        결과는 {"keywords": ["키워드1", "키워드2", "키워드3"]} 형태의 JSON으로 반환하세요.
                        """
                        response = client.chat.completions.create(
                            model="gpt-4o-mini",
                            messages=[
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": pdf_full_text[:3000]}
                            ],
                            response_format={"type": "json_object"}
                        )
                        ai_keywords = json.loads(response.choices[0].message.content)["keywords"]
                    except Exception:
                        ai_keywords = ["키워드 추출 실패"]
                        
                    full_memo_content = f"[PDF 요약 📄] PDF 업로드: {uploaded_pdf.name}\n\n키워드: {', '.join(ai_keywords)}\n\n{pdf_full_text}"
                    if insert_memo_to_supabase(full_memo_content):
                        st.success("PDF에서 추출한 텍스트가 메모로 저장되었습니다! '메모' 탭에서 확인하세요.")
                    else:
                        st.error("메모 저장 실패")
        except Exception:
            st.error("PDF 파일만 업로드할 수 있습니다.")

# ------------------------------------------
# 3. '나만의 AI 튜터' 탭
# ------------------------------------------
elif menu == "나만의 AI 튜터":
    st.title("📖 나만의 AI 튜터")
    
    # URL 파라미터를 통해 화면 라우팅 처리
    session_id = st.query_params.get('session_id')
    page = st.query_params.get('page', 'list')

    # --- [화면 1] 세션 상세 화면 ---
    if session_id:
        if st.button("🔙 목록으로 돌아가기", key="backtolist_detail"):
            st.query_params.clear()  # 파라미터 초기화
            # 다른 세션 진입을 위해 퀴즈 관련 상태 초기화
            if "quiz_answers" in st.session_state: del st.session_state["quiz_answers"]
            st.rerun()
            
        session_data = fetch_tutor_session(session_id)
        if not session_data:
            st.warning("세션을 찾을 수 없습니다. 목록으로 돌아갑니다.")
            st.query_params.clear()
            st.rerun()
            
        # 세션 데이터 로드
        summary_json = session_data.get("summary", {})
        quiz_json = session_data.get("quiz", {})
        if "quiz_answers" not in st.session_state:
            st.session_state.quiz_answers = {}
        st.session_state.tutor_chat = session_data.get("chat_history") or []

        tab1, tab2, tab3 = st.tabs(["요약 노트", "확인 퀴즈", "AI 질문하기"])

        with tab1:
            st.markdown("📘 **PDF 핵심 요약**")
            st.info(summary_json.get("summary", "-"))
            st.markdown("🟠 **주요 키워드**")
            kw_list = summary_json.get("keywords", [])
            if isinstance(kw_list, str): kw_list = [kw_list]
            st.write(", ".join([f"`{k}`" for k in kw_list]) if kw_list else "-")
            st.markdown("📝 **난이도:** " + str(summary_json.get("level", "-")))

        with tab2:
            st.markdown("#### 자동 생성 4지선다 퀴즈")
            q_list = quiz_json.get("questions", [])
            for qidx, q in enumerate(q_list):
                st.markdown(f"---\n##### Q{qidx+1}. {q.get('question','')}\n")
                opts = q.get("options", [])
                ans_idx = q.get("answer", 0)
                exp = q.get("explanation", "?")
                
                if len(opts) == 4:
                    cols = st.columns(4)
                    for oidx, opt in enumerate(opts):
                        # 각 버튼의 고유 키 생성
                        if cols[oidx].button(opt, key=f"sess_{session_id}_q{qidx}_o{oidx}"):
                            st.session_state.quiz_answers[qidx] = oidx
                            
                if qidx in st.session_state.quiz_answers:
                    user_ans = st.session_state.quiz_answers[qidx]
                    is_correct = user_ans == ans_idx
                    st.write(f"**정답:** {opts[ans_idx]} {'✅' if is_correct else '❌'}")
                    st.info(f"해설: {exp}")
                    
        with tab3:
            st.markdown("### 🤖 문서 & 퀴즈 AI 질문하기 (챗봇)")
            
            # 시스템 프롬프트 구성
            system_info = (
                f"PDF 요약: {summary_json.get('summary','-')}\n"
                f"주요 키워드: {', '.join(kw_list)}\n퀴즈 목록:"
            )
            for qidx, q in enumerate(q_list):
                system_info += f"\nQ{qidx+1}: {q.get('question', '')} (정답:{q.get('options',[])[q.get('answer',0)]})"
                
            wrong_ids = [i for i, ans in st.session_state.quiz_answers.items() if i < len(q_list) and ans != q_list[i].get('answer', 0)]
            if wrong_ids:
                system_info += "\n틀린 문제(복습):\n" + "\n".join([f"Q{i+1}: {q_list[i].get('question','')}, 정답: {q_list[i].get('options',[])[q_list[i].get('answer',0)]}" for i in wrong_ids])

            # 기존 채팅 기록 출력
            for role, c in st.session_state.tutor_chat:
                name = "🙋‍♂️ 질문" if role == "user" else "🤖 튜터답변"
                st.markdown(f"**{name}:** {c}")

            # 질문 폼
            user_prompt = st.text_input("질문을 입력하세요.", key="quiz_user_q")
            if st.button("질문 보내기") and user_prompt:
                st.session_state.tutor_chat.append(("user", user_prompt))
                with st.spinner("AI가 답변을 준비 중입니다..."):
                    ai_chat = client.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=[
                            {"role": "system", "content": system_info},
                            *[{"role": role, "content": c} for role, c in st.session_state.tutor_chat],
                        ],
                        response_format={"type": "text"}
                    )
                    ai_answer = ai_chat.choices[0].message.content
                    st.session_state.tutor_chat.append(("assistant", ai_answer))
                    
                    # 채팅 기록 DB 업데이트
                    supa_chat = [[role, msg] for role, msg in st.session_state.tutor_chat]
                    patch_tutor_chat(session_id, supa_chat)
                st.rerun()

            # 오답 복습 버튼
            if wrong_ids:
                if st.button("틀린 문제 복습하기"):
                    for i in wrong_ids:
                        prob = q_list[i]
                        qtxt = prob.get('question','')
                        atxt = prob.get('options',[])[prob.get('answer',0)]
                        prompt = f"아래 문제와 정답을 초등학생도 이해할 수 있게 쉽게 설명해줘.\nQ: {qtxt}\n정답: {atxt}"
                        
                        with st.spinner(f"Q{i+1} 해설 생성 중..."):
                            ai_chat = client.chat.completions.create(
                                model="gpt-4o-mini",
                                messages=[
                                    {"role": "system", "content": system_info},
                                    {"role": "user", "content": prompt}
                                ],
                                response_format={"type": "text"}
                            )
                            ai_answer = ai_chat.choices[0].message.content
                            st.session_state.tutor_chat.append(("assistant", ai_answer))
                            
                            supa_chat = [[role, msg] for role, msg in st.session_state.tutor_chat]
                            patch_tutor_chat(session_id, supa_chat)
                            
                        st.info(f"복습 Q{i+1}: {qtxt}\n정답: {atxt}")
                        st.write(ai_answer)
                        
    # --- [화면 2] 새 PDF 업로드 화면 ---
    elif page == 'upload':
        if st.button("🔙 목록으로 돌아가기", key="backtolist_upload"):
            st.query_params.clear()
            st.rerun()
            
        st.header('새 PDF 업로드 시작')
        uploaded_file = st.file_uploader("학습할 PDF 파일을 업로드하세요", type=["pdf"], key="tutor_pdf_upload")
        
        if uploaded_file is not None:
            try:
                with st.spinner("텍스트를 추출하고 있습니다..."):
                    reader = PdfReader(uploaded_file)
                    texts = [page.extract_text() for page in reader.pages]
                st.success(f"총 {len(texts)}페이지의 텍스트를 성공적으로 추출했습니다!")
                
                full_text = (" ".join(texts)).strip().replace("\n", " ")[:3000]
                
                with st.spinner("요약 노트 생성 중..."):
                    sys_prompt = (
                        "다음 텍스트를 읽고 다음 JSON 포맷에 맞춰 요약을 반환하세요. "
                        "형식: {\"summary\": \"핵심 요약 (3문장)\", "
                        "\"keywords\": [\"주요 키워드1\", ... 5개], \"level\": \"상|중|하\"}"
                        "(항상 JSON으로만 출력하세요)"
                    )
                    try:
                        resp = client.chat.completions.create(
                            model="gpt-4o-mini",
                            messages=[{"role": "system", "content": sys_prompt}, {"role": "user", "content": full_text}],
                            response_format={"type": "json_object"}
                        )
                        summary_json = json.loads(resp.choices[0].message.content)
                    except Exception as e:
                        summary_json = {"summary": "오류: " + str(e), "keywords": [], "level": "-"}
                        
                with st.spinner("퀴즈를 자동 생성 중..."):
                    quiz_prompt = '''
                    당신은 학습 퀴즈를 만드는 도우미입니다.
                    주어진 요약을 바탕으로 4지선다 퀴즈 3문항을 만드세요.
                    각 문항은 question, options(4개), answer(정답 인덱스, 0부터 시작), explanation을 포함해야 합니다.
                    결과는 {"questions": [...]} 형태의 JSON으로 반환하세요.
                    '''
                    try:
                        quiz_resp = client.chat.completions.create(
                            model="gpt-4o-mini",
                            messages=[
                                {"role": "system", "content": quiz_prompt},
                                {"role": "user", "content": summary_json.get("summary", "")}
                            ],
                            response_format={"type": "json_object"}
                        )
                        quiz_json = json.loads(quiz_resp.choices[0].message.content)
                    except Exception as e:
                        quiz_json = {"questions": [{"question": f"오류: {e}", "options": [], "answer": 0, "explanation": ""}]}
                        
                # DB 저장 후 해당 세션 화면으로 바로 이동
                session_row = insert_tutor_session(summary_json, quiz_json)
                st.query_params.clear()
                st.query_params['session_id'] = str(session_row["id"])
                
                # 퀴즈 상태 초기화
                if "quiz_answers" in st.session_state: del st.session_state["quiz_answers"]
                st.rerun()
                
            except Exception as e:
                st.error(f"오류 발생: {e}")

    # --- [화면 3] 지난 학습 세션 목록 화면 ---
    else:
        st.header('🗂️ 지난 학습 세션')
        
        # 새 PDF 업로드 버튼
        if st.button('➕ 새 PDF로 시작하기', use_container_width=True):
            st.query_params.clear()
            st.query_params['page'] = 'upload'
            st.rerun()
            
        st.markdown("---")
        
        # 목록은 session_state를 거치지 않고 항상 여기서 새롭게 불러옵니다.
        sessions = fetch_tutor_sessions_list()
        
        if sessions:
            for sess in sessions:
                created = sess.get('created_at', '')[:16].replace('T', ' ')
                
                # summary가 JSON 객체(dict)인 경우와 단순 텍스트인 경우를 모두 처리
                summary_data = sess.get('summary', {})
                if isinstance(summary_data, dict):
                    summary_text = summary_data.get('summary', '요약 없음')
                else:
                    summary_text = str(summary_data)
                
                display_label = f"🕒 {created} | 📝 {summary_text[:40]}..."
                
                # 버튼을 클릭하면 URL Parameter를 변경하여 상세화면으로 이동
                if st.button(display_label, key=f"sessbtn_{sess['id']}", use_container_width=True):
                    st.query_params.clear()
                    st.query_params['session_id'] = sess['id']
                    st.rerun()
        else:
            st.info('저장된 학습 세션이 없습니다.')