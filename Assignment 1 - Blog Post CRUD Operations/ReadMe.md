# Blog Management API

A FastAPI-based blog management system with CRUD operations, authentication, likes, and comments functionality.

## Features

- **User Authentication**: JWT-based authentication system
- **Blog CRUD Operations**: Create, read, update, delete blog posts
- **Like System**: Users can like posts (one like per user per post)
- **Comment System**: Users can comment on posts and view all comments
- **Authorization**: Protected write operations with JWT tokens

## Setup Instructions

### Prerequisites

- Python 3.8+
- pip

### Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd backend-intern-crud
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Run the application:
```bash
python src/main.py
```

The API will be available at `http://localhost:8000`

### API Documentation

Interactive API documentation is available at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## API Endpoints

### Authentication

- `POST /api/auth/register` - Register a new user
- `POST /api/auth/login` - Login and get JWT token

### Blog Posts

- `GET /api/posts` - Get all blog posts
- `GET /api/posts/{id}` - Get a specific blog post
- `POST /api/posts` - Create a new blog post (Auth required)
- `PUT /api/posts/{id}` - Update a blog post (Auth required, author only)
- `DELETE /api/posts/{id}` - Delete a blog post (Auth required, author only)

### Likes

- `POST /api/posts/{id}/like` - Like a blog post (Auth required)

### Comments

- `POST /api/posts/{id}/comment` - Add a comment to a blog post (Auth required)
- `GET /api/posts/{id}/comments` - Get all comments for a blog post

## Authentication

All write operations require authentication. Include the JWT token in the Authorization header:

```
Authorization: Bearer <your-jwt-token>
```

## Sample Usage

1. **Register a user**:
```bash
curl -X POST "http://localhost:8000/api/auth/register" \
     -H "Content-Type: application/json" \
     -d '{"email": "user@example.com", "password": "password123", "name": "John Doe"}'
```

2. **Login**:
```bash
curl -X POST "http://localhost:8000/api/auth/login" \
     -H "Content-Type: application/json" \
     -d '{"email": "user@example.com", "password": "password123"}'
```

3. **Create a blog post**:
```bash
curl -X POST "http://localhost:8000/api/posts" \
     -H "Authorization: Bearer <your-token>" \
     -H "Content-Type: application/json" \
     -d '{"title": "My First Post", "content": "This is the content of my first post."}'
```

4. **Like a post**:
```bash
curl -X POST "http://localhost:8000/api/posts/1/like" \
     -H "Authorization: Bearer <your-token>"
```

5. **Add a comment**:
```bash
curl -X POST "http://localhost:8000/api/posts/1/comment" \
     -H "Authorization: Bearer <your-token>" \
     -H "Content-Type: application/json" \
     -d '{"content": "Great post!"}'
```

## Database

The application uses SQLite for simplicity. The database file (`blog.db`) will be created automatically when the application starts.

## Project Structure

```
backend-intern-crud/
├── src/
│   └── main.py
├── requirements.txt
├── README.md
└── postman_collection.json
```

## Security Features

- JWT token authentication
- Password hashing using SHA-256
- Authorization checks for write operations
- User-specific operations (users can only edit their own posts)
- Duplicate like prevention

## Testing

Import the provided Postman collection to test all endpoints with sample requests and responses.