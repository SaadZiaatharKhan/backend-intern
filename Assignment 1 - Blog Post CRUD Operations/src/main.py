from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime, timedelta
import jwt
import hashlib
import sqlite3
import os
from contextlib import contextmanager

app = FastAPI(title="Blog Management API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security
security = HTTPBearer()
SECRET_KEY = "your-secret-key-here"
ALGORITHM = "HS256"

# Database setup
DB_NAME = "blog.db"

def init_db():
    """Initialize the database with required tables"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Users table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Blog posts table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS blog_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            author_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (author_id) REFERENCES users (id)
        )
    """)
    
    # Likes table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            post_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (post_id) REFERENCES blog_posts (id),
            UNIQUE(user_id, post_id)
        )
    """)
    
    # Comments table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            post_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (post_id) REFERENCES blog_posts (id)
        )
    """)
    
    conn.commit()
    conn.close()

@contextmanager
def get_db():
    """Database connection context manager"""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

# Pydantic models
class UserCreate(BaseModel):
    email: EmailStr
    password: str
    name: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class BlogPostCreate(BaseModel):
    title: str
    content: str

class BlogPostUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None

class CommentCreate(BaseModel):
    content: str

class BlogPostResponse(BaseModel):
    id: int
    title: str
    content: str
    author_id: int
    author_name: str
    created_at: str
    updated_at: str
    likes_count: int

class CommentResponse(BaseModel):
    id: int
    content: str
    user_id: int
    user_name: str
    created_at: str

# Utility functions
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def create_access_token(user_id: int, email: str):
    payload = {
        "user_id": user_id,
        "email": email,
        "exp": datetime.utcnow() + timedelta(hours=24)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("user_id")
        email = payload.get("email")
        if user_id is None or email is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        return {"user_id": user_id, "email": email}
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

# Auth endpoints
@app.post("/api/auth/register")
async def register(user: UserCreate):
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Check if user already exists
        cursor.execute("SELECT id FROM users WHERE email = ?", (user.email,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="Email already registered")
        
        # Create user
        password_hash = hash_password(user.password)
        cursor.execute(
            "INSERT INTO users (email, password_hash, name) VALUES (?, ?, ?)",
            (user.email, password_hash, user.name)
        )
        conn.commit()
        
        return {"message": "User created successfully"}

@app.post("/api/auth/login")
async def login(user: UserLogin):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, password_hash, name FROM users WHERE email = ?",
            (user.email,)
        )
        db_user = cursor.fetchone()
        
        if not db_user or db_user[2] != hash_password(user.password):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        token = create_access_token(db_user[0], db_user[1])
        return {"access_token": token, "token_type": "bearer"}

# Blog post endpoints
@app.post("/api/posts", status_code=status.HTTP_201_CREATED)
async def create_blog_post(post: BlogPostCreate, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO blog_posts (title, content, author_id) VALUES (?, ?, ?)",
            (post.title, post.content, current_user["user_id"])
        )
        conn.commit()
        
        post_id = cursor.lastrowid
        return {"id": post_id, "message": "Blog post created successfully"}

@app.get("/api/posts", response_model=List[BlogPostResponse])
async def get_all_posts():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                bp.id, bp.title, bp.content, bp.author_id, u.name as author_name,
                bp.created_at, bp.updated_at,
                COALESCE(likes_count, 0) as likes_count
            FROM blog_posts bp
            JOIN users u ON bp.author_id = u.id
            LEFT JOIN (
                SELECT post_id, COUNT(*) as likes_count 
                FROM likes 
                GROUP BY post_id
            ) l ON bp.id = l.post_id
            ORDER BY bp.created_at DESC
        """)
        
        posts = []
        for row in cursor.fetchall():
            posts.append(BlogPostResponse(
                id=row[0],
                title=row[1],
                content=row[2],
                author_id=row[3],
                author_name=row[4],
                created_at=row[5],
                updated_at=row[6],
                likes_count=row[7]
            ))
        
        return posts

@app.get("/api/posts/{post_id}", response_model=BlogPostResponse)
async def get_post(post_id: int):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                bp.id, bp.title, bp.content, bp.author_id, u.name as author_name,
                bp.created_at, bp.updated_at,
                COALESCE(likes_count, 0) as likes_count
            FROM blog_posts bp
            JOIN users u ON bp.author_id = u.id
            LEFT JOIN (
                SELECT post_id, COUNT(*) as likes_count 
                FROM likes 
                GROUP BY post_id
            ) l ON bp.id = l.post_id
            WHERE bp.id = ?
        """, (post_id,))
        
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Post not found")
        
        return BlogPostResponse(
            id=row[0],
            title=row[1],
            content=row[2],
            author_id=row[3],
            author_name=row[4],
            created_at=row[5],
            updated_at=row[6],
            likes_count=row[7]
        )

@app.put("/api/posts/{post_id}")
async def update_post(post_id: int, post: BlogPostUpdate, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Check if post exists and user is author
        cursor.execute("SELECT author_id FROM blog_posts WHERE id = ?", (post_id,))
        db_post = cursor.fetchone()
        if not db_post:
            raise HTTPException(status_code=404, detail="Post not found")
        if db_post[0] != current_user["user_id"]:
            raise HTTPException(status_code=403, detail="Not authorized to update this post")
        
        # Update post
        update_fields = []
        params = []
        if post.title is not None:
            update_fields.append("title = ?")
            params.append(post.title)
        if post.content is not None:
            update_fields.append("content = ?")
            params.append(post.content)
        
        if update_fields:
            update_fields.append("updated_at = CURRENT_TIMESTAMP")
            params.append(post_id)
            
            cursor.execute(
                f"UPDATE blog_posts SET {', '.join(update_fields)} WHERE id = ?",
                params
            )
            conn.commit()
        
        return {"message": "Post updated successfully"}

@app.delete("/api/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(post_id: int, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Check if post exists and user is author
        cursor.execute("SELECT author_id FROM blog_posts WHERE id = ?", (post_id,))
        db_post = cursor.fetchone()
        if not db_post:
            raise HTTPException(status_code=404, detail="Post not found")
        if db_post[0] != current_user["user_id"]:
            raise HTTPException(status_code=403, detail="Not authorized to delete this post")
        
        # Delete post (cascading will handle likes and comments)
        cursor.execute("DELETE FROM likes WHERE post_id = ?", (post_id,))
        cursor.execute("DELETE FROM comments WHERE post_id = ?", (post_id,))
        cursor.execute("DELETE FROM blog_posts WHERE id = ?", (post_id,))
        conn.commit()

# Like functionality
@app.post("/api/posts/{post_id}/like")
async def like_post(post_id: int, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Check if post exists
        cursor.execute("SELECT id FROM blog_posts WHERE id = ?", (post_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Post not found")
        
        # Check if user already liked the post
        cursor.execute("SELECT id FROM likes WHERE user_id = ? AND post_id = ?", 
                      (current_user["user_id"], post_id))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="Post already liked")
        
        # Add like
        cursor.execute("INSERT INTO likes (user_id, post_id) VALUES (?, ?)",
                      (current_user["user_id"], post_id))
        conn.commit()
        
        return {"message": "Post liked successfully"}

# Comment functionality
@app.post("/api/posts/{post_id}/comment", status_code=status.HTTP_201_CREATED)
async def add_comment(post_id: int, comment: CommentCreate, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Check if post exists
        cursor.execute("SELECT id FROM blog_posts WHERE id = ?", (post_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Post not found")
        
        # Add comment
        cursor.execute("INSERT INTO comments (user_id, post_id, content) VALUES (?, ?, ?)",
                      (current_user["user_id"], post_id, comment.content))
        conn.commit()
        
        comment_id = cursor.lastrowid
        return {"id": comment_id, "message": "Comment added successfully"}

@app.get("/api/posts/{post_id}/comments", response_model=List[CommentResponse])
async def get_comments(post_id: int):
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Check if post exists
        cursor.execute("SELECT id FROM blog_posts WHERE id = ?", (post_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Post not found")
        
        # Get comments
        cursor.execute("""
            SELECT c.id, c.content, c.user_id, u.name as user_name, c.created_at
            FROM comments c
            JOIN users u ON c.user_id = u.id
            WHERE c.post_id = ?
            ORDER BY c.created_at ASC
        """, (post_id,))
        
        comments = []
        for row in cursor.fetchall():
            comments.append(CommentResponse(
                id=row[0],
                content=row[1],
                user_id=row[2],
                user_name=row[3],
                created_at=row[4]
            ))
        
        return comments

# Initialize database on startup
@app.on_event("startup")
async def startup():
    init_db()

@app.get("/")
async def root():
    return {"message": "Blog Management API is running!"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)