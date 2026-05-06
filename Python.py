import streamlit as st
import mysql.connector
import pandas as pd
import hashlib
from datetime import datetime

# --- DATABASE ENGINE ---
class ArticleDB:
    def __init__(self):
        self.config = {
            'host': 'localhost',
            'user': 'root',
            'password': 'your_password', # UPDATE THIS
            'database': 'ArticlePlatform'
        }

    def query(self, sql, params=None, fetch=False):
        conn = mysql.connector.connect(**self.config)
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params or ())
        res = cursor.fetchall() if fetch else None
        conn.commit()
        cursor.close()
        conn.close()
        return res

db = ArticleDB()

# --- AUTH LOGIC ---
def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()

if 'user' not in st.session_state: st.session_state.user = None

# --- UI PAGES ---
def show_feed():
    st.title("📰 Knowledge Hub")
    
    # Search and Filter
    col1, col2 = st.columns([2, 1])
    search = col1.text_input("Search articles...")
    cat_filter = col2.selectbox("Category", ["All"] + [c['name'] for c in db.query("SELECT name FROM categories", fetch=True)])
    
    query = """
        SELECT a.*, u.username, c.name as category, (SELECT COUNT(*) FROM likes WHERE article_id = a.article_id) as likes
        FROM articles a 
        JOIN users u ON a.author_id = u.user_id 
        JOIN categories c ON a.category_id = c.category_id
        WHERE a.status = 'Published'
    """
    params = []
    if search:
        query += " AND (a.title LIKE %s OR a.content LIKE %s)"
        params.extend([f"%{search}%", f"%{search}%"])
    if cat_filter != "All":
        query += " AND c.name = %s"
        params.append(cat_filter)
        
    articles = db.query(query + " ORDER BY created_at DESC", params, fetch=True)

    for art in articles:
        with st.container(border=True):
            st.subheader(art['title'])
            st.caption(f"By {art['username']} | {art['category']} | 📅 {art['created_at'].strftime('%Y-%m-%d')}")
            # Show preview
            st.markdown(art['content'][:200] + "...")
            if st.button("Read Full Article", key=f"read_{art['article_id']}"):
                st.session_state.viewing_article = art['article_id']
                st.rerun()

def view_article(article_id):
    # Increment View
    db.query("UPDATE articles SET views = views + 1 WHERE article_id = %s", (article_id,))
    
    art = db.query("""
        SELECT a.*, u.username, c.name as category, 
        (SELECT COUNT(*) FROM likes WHERE article_id = a.article_id) as like_count
        FROM articles a JOIN users u ON a.author_id = u.user_id 
        JOIN categories c ON a.category_id = c.category_id
        WHERE article_id = %s""", (article_id,), fetch=True)[0]
    
    if st.button("← Back to Feed"):
        st.session_state.viewing_article = None
        st.rerun()
        
    st.title(art['title'])
    st.caption(f"Published by {art['username']} in {art['category']}")
    st.divider()
    st.markdown(art['content'])
    st.divider()
    
    col1, col2 = st.columns(2)
    col1.metric("Total Views", art['views'])
    col2.metric("Likes", art['like_count'])
    
    if st.session_state.user:
        if st.button("❤️ Like Article"):
            try:
                db.query("INSERT INTO likes (user_id, article_id) VALUES (%s, %s)", 
                         (st.session_state.user['user_id'], article_id))
                st.toast("Liked!")
            except:
                st.warning("You already liked this.")

def author_dashboard():
    st.title("✍️ Author Studio")
    tab1, tab2, tab3 = st.tabs(["My Articles", "Write New", "Analytics"])
    
    with tab1:
        my_arts = db.query("SELECT * FROM articles WHERE author_id = %s", (st.session_state.user['user_id'],), fetch=True)
        if my_arts:
            st.table(pd.DataFrame(my_arts)[['title', 'status', 'views', 'created_at']])
        else:
            st.info("You haven't written anything yet.")

    with tab2:
        with st.form("editor"):
            title = st.text_input("Article Title")
            cat_list = db.query("SELECT * FROM categories", fetch=True)
            category = st.selectbox("Category", options=[c['category_id'] for c in cat_list], 
                                    format_func=lambda x: [c['name'] for c in cat_list if c['category_id'] == x][0])
            content = st.text_area("Content (Supports Markdown)", height=300)
            status = st.select_slider("Status", options=['Draft', 'Published'])
            if st.form_submit_button("Save Article"):
                db.query("INSERT INTO articles (author_id, category_id, title, content, status) VALUES (%s, %s, %s, %s, %s)",
                         (st.session_state.user['user_id'], category, title, content, status))
                st.success("Article Saved!")

    with tab3:
        stats = db.query("""SELECT title, views FROM articles WHERE author_id = %s""", (st.session_state.user['user_id'],), fetch=True)
        if stats:
            df = pd.DataFrame(stats)
            st.bar_chart(df.set_index('title'))

# --- MAIN APP ---
def main():
    st.set_page_config(page_title="DevWrite Platform", layout="wide")
    
    # Sidebar Navigation
    with st.sidebar:
        if not st.session_state.user:
            st.title("🔐 Login")
            u = st.text_input("Username")
            p = st.text_input("Password", type="password")
            if st.button("Login"):
                user = db.query("SELECT * FROM users WHERE username=%s AND password_hash=%s", (u, hash_pw(p)), fetch=True)
                if user:
                    st.session_state.user = user[0]
                    st.rerun()
            if st.button("Create Reader Account"):
                db.query("INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)", 
                         (u, f"{u}@example.com", hash_pw(p)))
                st.success("Account Created! Login now.")
        else:
            st.write(f"Logged in as: **{st.session_state.user['username']}**")
            mode = st.radio("Navigate", ["Browse Feed", "Author Dashboard", "Logout"])
            if mode == "Logout":
                st.session_state.user = None
                st.rerun()
            return mode

    # Page Routing
    mode = "Browse Feed" if not st.session_state.user else main()
    
    if 'viewing_article' in st.session_state and st.session_state.viewing_article:
        view_article(st.session_state.viewing_article)
    elif mode == "Browse Feed":
        show_feed()
    elif mode == "Author Dashboard":
        author_dashboard()

if __name__ == "__main__":
    if 'viewing_article' not in st.session_state: st.session_state.viewing_article = None
    main()