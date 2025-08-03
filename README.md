# Social Sharing App

A Flask-based web application for sharing posts and files, with user authentication and admin features.

## Features

- User authentication system
- Post creation and management
- File upload functionality
- Admin panel with user management
- Responsive frontend design

## Setup Instructions

1. Install dependencies:
   ```
   pip install flask
   ```

2. Run the application:
   ```
   python app.py
   ```

3. Access the application at http://localhost:5000

## Default Admin Credentials

- Username: admin
- Password: admin123

## Project Structure

- `app.py` - Main application file with backend logic
- `templates/` - HTML templates for the web interface
- `static/` - CSS and JavaScript files
- `uploads/` - Directory for uploaded files
- `database.db` - SQLite database (created on first run)

## Routes

- `/` - Home page
- `/login` - User login
- `/register` - User registration
- `/logout` - Logout
- `/post` - Create new post
- `/upload` - Upload files
- `/files/<filename>` - Download files
- `/delete_post/<post_id>` - Delete posts
- `/admin` - Admin panel
- `/admin/action` - Admin actions

## API Endpoints

- `/api/posts` - Get all posts (JSON)
- `/api/user/files` - Get logged in user's files (JSON)