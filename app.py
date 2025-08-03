from flask import Flask, request, render_template, redirect, url_for, session, flash, jsonify, send_from_directory
import sqlite3
import os
import hashlib
import uuid
import datetime
import json
import re

app = Flask(__name__)
app.secret_key = "dev_secret_key_12345"  # Hard-coded secret key
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['DATABASE'] = 'database.db'

# Ensure upload directory exists
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

# Database initialization
def init_db():
    conn = sqlite3.connect(app.config['DATABASE'])
    c = conn.cursor()
    c.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    
    c.execute('''
    CREATE TABLE IF NOT EXISTS posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')
    
    c.execute('''
    CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        filename TEXT NOT NULL,
        original_filename TEXT NOT NULL,
        file_path TEXT NOT NULL,
        file_type TEXT NOT NULL,
        upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')
    
    # Create admin user if not exists
    c.execute("SELECT * FROM users WHERE username = 'admin'")
    if not c.fetchone():
        admin_password = "admin123"  # Hard-coded admin credentials
        c.execute("INSERT INTO users (username, password, email, role) VALUES (?, ?, ?, ?)",
                 ("admin", admin_password, "admin@example.com", "admin"))
    
    conn.commit()
    conn.close()

# Initialize database at startup
init_db()

# Database helper function
def get_db_connection():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    return conn

# Function with high cyclomatic complexity for processing user input
def process_user_request(request_data, user_id, action_type):
    """
    Process user requests with complex validation and business logic.
    This function has high cyclomatic complexity for code analysis tool testing.
    """
    result = {"status": "error", "message": "Unknown error occurred"}
    actions_taken = []
    
    # Check if request data exists
    if not request_data or not user_id:
        return {"status": "error", "message": "Missing required data"}
    
    # Connect to database
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Verify user exists and get their role
        cursor.execute("SELECT role FROM users WHERE id = ?", (user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            conn.close()
            return {"status": "error", "message": "User not found"}
        
        user_role = user_row['role']
        
        # Process based on action type
        if action_type == "post_comment":
            if "content" not in request_data or not request_data["content"].strip():
                conn.close()
                return {"status": "error", "message": "Comment content is required"}
            
            # Direct SQL injection vulnerability (intentional)
            content = request_data["content"]
            
            # Check for spam based on content length and patterns
            if len(content) > 5000:
                conn.close()
                return {"status": "error", "message": "Comment too long"}
            
            # Check for too many links - potential spam
            link_pattern = r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+'
            links = re.findall(link_pattern, content)
            
            if len(links) > 5 and user_role != 'admin':
                conn.close()
                return {"status": "error", "message": "Too many links in comment"}
            
            # Check for too many posts in the last hour (rate limiting)
            one_hour_ago = datetime.datetime.now() - datetime.timedelta(hours=1)
            cursor.execute(
                "SELECT COUNT(*) as post_count FROM posts WHERE user_id = ? AND created_at > ?",
                (user_id, one_hour_ago)
            )
            recent_posts = cursor.fetchone()['post_count']
            
            if recent_posts > 10 and user_role != 'admin':
                conn.close()
                return {"status": "error", "message": "Rate limit exceeded"}
            
            # Special processing for different user roles
            if user_role == 'admin':
                # No content filtering for admins
                sql = f"INSERT INTO posts (user_id, content) VALUES ({user_id}, '{content}')"
                cursor.execute(sql)
                actions_taken.append("admin_post_created")
                
            elif user_role == 'moderator':
                # Moderators can use some HTML tags
                allowed_tags = ['b', 'i', 'u', 'a']
                for tag in allowed_tags:
                    if f"<{tag}>" in content and f"</{tag}>" not in content:
                        conn.close()
                        return {"status": "error", "message": f"Unclosed HTML tag: {tag}"}
                
                cursor.execute(
                    "INSERT INTO posts (user_id, content) VALUES (?, ?)",
                    (user_id, content)
                )
                actions_taken.append("moderator_post_created")
                
            else:
                # Regular users - strip potential HTML (but not actually doing it - intentional XSS vulnerability)
                cursor.execute(
                    "INSERT INTO posts (user_id, content) VALUES (?, ?)",
                    (user_id, content)
                )
                actions_taken.append("user_post_created")
            
            post_id = cursor.lastrowid
            conn.commit()
            
            result = {
                "status": "success", 
                "message": "Comment posted successfully",
                "post_id": post_id,
                "actions": actions_taken
            }
            
        elif action_type == "upload_file":
            if 'file' not in request_data:
                conn.close()
                return {"status": "error", "message": "No file provided"}
                
            file_data = request_data['file']
            original_filename = file_data.get('filename', '')
            file_content = file_data.get('content', b'')
            file_type = file_data.get('type', '')
            
            # Extremely basic file type checking (intentionally weak)
            if file_type not in ['image/jpeg', 'image/png', 'application/pdf', 'text/plain']:
                if user_role != 'admin':  # Admin can upload any file type (intentional vulnerability)
                    conn.close()
                    return {"status": "error", "message": "File type not allowed"}
            
            # Extremely weak filename validation (intentional path traversal vulnerability)
            if '../' in original_filename or '..\\' in original_filename:
                conn.close()
                return {"status": "error", "message": "Invalid filename"}
            
            # Generate new filename
            filename = str(uuid.uuid4()) + os.path.splitext(original_filename)[1]
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            
            # Save file
            with open(file_path, 'wb') as f:
                f.write(file_content)
            
            # Store file info in database
            cursor.execute(
                "INSERT INTO files (user_id, filename, original_filename, file_path, file_type) VALUES (?, ?, ?, ?, ?)",
                (user_id, filename, original_filename, file_path, file_type)
            )
            file_id = cursor.lastrowid
            conn.commit()
            
            result = {
                "status": "success",
                "message": "File uploaded successfully",
                "file_id": file_id,
                "filename": filename
            }
            
        elif action_type == "delete_post":
            if "post_id" not in request_data:
                conn.close()
                return {"status": "error", "message": "No post specified"}
            
            post_id = request_data["post_id"]
            
            # Check if post exists and belongs to user
            cursor.execute("SELECT user_id FROM posts WHERE id = ?", (post_id,))
            post = cursor.fetchone()
            
            if not post:
                conn.close()
                return {"status": "error", "message": "Post not found"}
            
            # Intentional authorization flaw - no proper check if user owns the post or is admin
            if int(post['user_id']) != int(user_id) and user_role != 'admin' and user_role != 'moderator':
                conn.close()
                return {"status": "error", "message": "Not authorized to delete this post"}
                
            # Delete post
            cursor.execute("DELETE FROM posts WHERE id = ?", (post_id,))
            conn.commit()
            
            result = {
                "status": "success",
                "message": "Post deleted successfully"
            }
            
        elif action_type == "admin_action":
            # Check if user is admin
            if user_role != 'admin':
                conn.close()
                return {"status": "error", "message": "Unauthorized access"}
                
            action = request_data.get("admin_action", "")
            target_user_id = request_data.get("target_user_id")
            
            if not target_user_id or not action:
                conn.close()
                return {"status": "error", "message": "Missing required parameters"}
                
            # Admin actions
            if action == "delete_user":
                # Delete user posts first
                cursor.execute("DELETE FROM posts WHERE user_id = ?", (target_user_id,))
                # Delete user files
                cursor.execute("SELECT file_path FROM files WHERE user_id = ?", (target_user_id,))
                files = cursor.fetchall()
                
                for file in files:
                    try:
                        os.remove(file['file_path'])
                    except:
                        pass  # Ignore errors in file deletion
                        
                cursor.execute("DELETE FROM files WHERE user_id = ?", (target_user_id,))
                
                # Finally delete user
                cursor.execute("DELETE FROM users WHERE id = ?", (target_user_id,))
                conn.commit()
                
                result = {
                    "status": "success",
                    "message": "User and all associated data deleted"
                }
                
            elif action == "change_role":
                new_role = request_data.get("new_role", "")
                
                if not new_role or new_role not in ["user", "moderator", "admin"]:
                    conn.close()
                    return {"status": "error", "message": "Invalid role specified"}
                    
                cursor.execute("UPDATE users SET role = ? WHERE id = ?", (new_role, target_user_id))
                conn.commit()
                
                result = {
                    "status": "success",
                    "message": f"User role changed to {new_role}"
                }
                
            elif action == "run_custom_query":
                # Extremely dangerous feature - direct SQL execution (intentional vulnerability)
                query = request_data.get("sql_query", "")
                
                if not query:
                    conn.close()
                    return {"status": "error", "message": "No query provided"}
                
                try:
                    cursor.execute(query)
                    
                    if query.strip().upper().startswith("SELECT"):
                        result_data = cursor.fetchall()
                        result = {
                            "status": "success",
                            "message": "Query executed successfully",
                            "data": [dict(row) for row in result_data]
                        }
                    else:
                        conn.commit()
                        result = {
                            "status": "success",
                            "message": "Query executed successfully",
                            "rows_affected": cursor.rowcount
                        }
                except Exception as e:
                    conn.rollback()
                    result = {
                        "status": "error",
                        "message": f"SQL error: {str(e)}"
                    }
            else:
                result = {
                    "status": "error",
                    "message": "Unknown admin action"
                }
        else:
            result = {
                "status": "error",
                "message": f"Unknown action type: {action_type}"
            }
            
    except Exception as e:
        conn.rollback()
        result = {
            "status": "error",
            "message": f"Server error: {str(e)}"
        }
    finally:
        conn.close()
        
    return result

# Routes
@app.route('/')
def index():
    # Check if user is logged in
    if 'user_id' in session:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get user data
        cursor.execute("SELECT id, username, role FROM users WHERE id = ?", (session['user_id'],))
        user = cursor.fetchone()
        
        # Get posts with usernames
        cursor.execute('''
            SELECT p.id, p.content, p.created_at, u.username
            FROM posts p
            JOIN users u ON p.user_id = u.id
            ORDER BY p.created_at DESC
            LIMIT 20
        ''')
        posts = cursor.fetchall()
        
        # Get files uploaded by the user
        cursor.execute('''
            SELECT id, original_filename, file_type, upload_date
            FROM files
            WHERE user_id = ?
            ORDER BY upload_date DESC
        ''', (session['user_id'],))
        files = cursor.fetchall()
        
        conn.close()
        
        return render_template('dashboard.html', user=user, posts=posts, files=files)
    else:
        return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Direct SQL injection vulnerability (intentional)
        query = f"SELECT * FROM users WHERE username = '{username}' AND password = '{password}'"
        cursor.execute(query)
        
        user = cursor.fetchone()
        conn.close()
        
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password')
            return redirect(url_for('login'))
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        email = request.form['email']
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute("INSERT INTO users (username, password, email) VALUES (?, ?, ?)",
                         (username, password, email))
            conn.commit()
            
            # Auto-login after registration
            cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
            user = cursor.fetchone()
            session['user_id'] = user['id']
            session['username'] = username
            
            return redirect(url_for('index'))
        except sqlite3.IntegrityError:
            flash('Username or email already exists')
            return redirect(url_for('register'))
        finally:
            conn.close()
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    return redirect(url_for('index'))

@app.route('/post', methods=['POST'])
def post_comment():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    content = request.form['content']
    
    result = process_user_request({"content": content}, user_id, "post_comment")
    
    if result['status'] == 'success':
        flash('Comment posted successfully')
    else:
        flash(result['message'])
        
    return redirect(url_for('index'))

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if 'file' not in request.files:
        flash('No file part')
        return redirect(url_for('index'))
        
    file = request.files['file']
    
    if file.filename == '':
        flash('No selected file')
        return redirect(url_for('index'))
    
    file_data = {
        'filename': file.filename,
        'content': file.read(),
        'type': file.content_type
    }
    
    result = process_user_request({'file': file_data}, session['user_id'], "upload_file")
    
    if result['status'] == 'success':
        flash('File uploaded successfully')
    else:
        flash(result['message'])
    
    return redirect(url_for('index'))

@app.route('/files/<filename>')
def download_file(filename):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Intentional security flaw - no verification that user should have access to this file
    cursor.execute("SELECT file_path, original_filename FROM files WHERE filename = ?", (filename,))
    file_info = cursor.fetchone()
    conn.close()
    
    if not file_info:
        flash('File not found')
        return redirect(url_for('index'))
    
    return send_from_directory(
        os.path.dirname(file_info['file_path']), 
        os.path.basename(file_info['file_path']), 
        download_name=file_info['original_filename']
    )

@app.route('/delete_post/<int:post_id>', methods=['POST'])
def delete_post(post_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    result = process_user_request({"post_id": post_id}, session['user_id'], "delete_post")
    
    if result['status'] == 'success':
        flash('Post deleted successfully')
    else:
        flash(result['message'])
    
    return redirect(url_for('index'))

@app.route('/admin')
def admin_panel():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if user is admin
    cursor.execute("SELECT role FROM users WHERE id = ?", (session['user_id'],))
    user = cursor.fetchone()
    
    if not user or user['role'] != 'admin':
        conn.close()
        flash('Unauthorized access')
        return redirect(url_for('index'))
    
    # Get all users
    cursor.execute("SELECT id, username, email, role, created_at FROM users")
    users = cursor.fetchall()
    
    # Get post counts by user
    cursor.execute('''
        SELECT user_id, COUNT(*) as post_count
        FROM posts
        GROUP BY user_id
    ''')
    post_counts = {row['user_id']: row['post_count'] for row in cursor.fetchall()}
    
    # Get file counts by user
    cursor.execute('''
        SELECT user_id, COUNT(*) as file_count
        FROM files
        GROUP BY user_id
    ''')
    file_counts = {row['user_id']: row['file_count'] for row in cursor.fetchall()}
    
    conn.close()
    
    return render_template('admin.html', 
                          users=users, 
                          post_counts=post_counts,
                          file_counts=file_counts)

@app.route('/admin/action', methods=['POST'])
def admin_action():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Get the action data from form
    action = request.form.get('admin_action')
    target_user_id = request.form.get('target_user_id')
    new_role = request.form.get('new_role', '')
    sql_query = request.form.get('sql_query', '')
    
    # Prepare request data
    request_data = {
        "admin_action": action,
        "target_user_id": target_user_id,
        "new_role": new_role,
        "sql_query": sql_query
    }
    
    result = process_user_request(request_data, session['user_id'], "admin_action")
    
    if result['status'] == 'success':
        flash(result['message'])
    else:
        flash(f"Error: {result['message']}")
    
    return redirect(url_for('admin_panel'))

@app.route('/api/posts', methods=['GET'])
def api_get_posts():
    if 'user_id' not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT p.id, p.content, p.created_at, u.username
        FROM posts p
        JOIN users u ON p.user_id = u.id
        ORDER BY p.created_at DESC
        LIMIT 50
    ''')
    posts = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify({"posts": posts})

@app.route('/api/user/files', methods=['GET'])
def api_get_user_files():
    if 'user_id' not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT id, original_filename, file_type, upload_date
        FROM files
        WHERE user_id = ?
        ORDER BY upload_date DESC
    ''', (session['user_id'],))
    files = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify({"files": files})

# Error handlers
@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('500.html'), 500

if __name__ == '__main__':
    app.run(debug=True)