// Frontend JavaScript for Social Sharing App

document.addEventListener('DOMContentLoaded', function() {
    // Flash message timeout
    const flashMessages = document.querySelectorAll('.alert');
    if (flashMessages) {
        flashMessages.forEach(message => {
            setTimeout(() => {
                message.style.opacity = '0';
                setTimeout(() => {
                    message.style.display = 'none';
                }, 500);
            }, 3000);
        });
    }

    // Form validation - very basic (intentionally weak)
    const forms = document.querySelectorAll('form');
    forms.forEach(form => {
        form.addEventListener('submit', function(e) {
            const requiredFields = form.querySelectorAll('[required]');
            let isValid = true;

            requiredFields.forEach(field => {
                if (!field.value.trim()) {
                    isValid = false;
                    field.classList.add('error');
                } else {
                    field.classList.remove('error');
                }
            });

            if (!isValid) {
                e.preventDefault();
                alert('Please fill in all required fields');
            }
        });
    });

    // Live comment preview (with XSS vulnerability - intentional)
    const contentTextarea = document.getElementById('content');
    const previewDiv = document.createElement('div');
    previewDiv.className = 'content-preview';
    previewDiv.style.padding = '10px';
    previewDiv.style.border = '1px solid #ddd';
    previewDiv.style.marginTop = '10px';
    previewDiv.style.borderRadius = '4px';
    previewDiv.style.display = 'none';
    previewDiv.innerHTML = '<strong>Preview:</strong><div class="preview-content"></div>';
    
    if (contentTextarea) {
        const previewContent = previewDiv.querySelector('.preview-content');
        contentTextarea.parentNode.insertBefore(previewDiv, contentTextarea.nextSibling);
        
        contentTextarea.addEventListener('input', function() {
            if (this.value.trim()) {
                previewDiv.style.display = 'block';
                // Intentional XSS vulnerability - direct innerHTML assignment
                previewContent.innerHTML = this.value;
            } else {
                previewDiv.style.display = 'none';
            }
        });
    }

    // Delete post confirmation
    const deleteForms = document.querySelectorAll('.post-actions form');
    deleteForms.forEach(form => {
        form.addEventListener('submit', function(e) {
            if (!confirm('Are you sure you want to delete this post?')) {
                e.preventDefault();
            }
        });
    });

    // API Integration - fetch posts
    const postsContainer = document.getElementById('posts-container');
    const refreshPostsBtn = document.getElementById('refresh-posts');
    
    if (refreshPostsBtn && postsContainer) {
        refreshPostsBtn.addEventListener('click', function() {
            fetch('/api/posts')
                .then(response => {
                    if (!response.ok) {
                        throw new Error('Network response was not ok');
                    }
                    return response.json();
                })
                .then(data => {
                    if (data.posts && data.posts.length > 0) {
                        postsContainer.innerHTML = '';
                        
                        data.posts.forEach(post => {
                            const postCard = document.createElement('div');
                            postCard.className = 'post-card';
                            
                            // Intentional XSS vulnerability - using innerHTML with unescaped content
                            postCard.innerHTML = `
                                <div class="post-header">
                                    <span class="username">${post.username}</span>
                                    <span class="timestamp">${post.created_at}</span>
                                </div>
                                <div class="post-content">
                                    ${post.content}
                                </div>
                                <div class="post-actions">
                                    <form action="/delete_post/${post.id}" method="post">
                                        <button type="submit" class="btn btn-danger btn-sm">Delete</button>
                                    </form>
                                </div>
                            `;
                            
                            postsContainer.appendChild(postCard);
                        });
                    } else {
                        postsContainer.innerHTML = '<p>No posts found.</p>';
                    }
                })
                .catch(error => {
                    console.error('Error fetching posts:', error);
                    postsContainer.innerHTML = '<p>Error loading posts. Please try again.</p>';
                });
        });
    }

    // Admin panel - SQL query result display
    const sqlForm = document.querySelector('form[action*="admin_action"]');
    const sqlResults = document.getElementById('sql-results');
    
    if (sqlForm && sqlResults) {
        sqlForm.addEventListener('submit', function(e) {
            const queryInput = this.querySelector('[name="sql_query"]');
            
            // Weak validation - allows potentially dangerous queries
            const query = queryInput.value.trim().toLowerCase();
            
            // Only perform very basic check for DROP commands
            if (query.includes('drop table') && !confirm('Warning: This query contains DROP TABLE statement. Are you sure?')) {
                e.preventDefault();
            }
        });
    }

    // File upload size check
    const fileInput = document.querySelector('input[type="file"]');
    if (fileInput) {
        fileInput.addEventListener('change', function() {
            const file = this.files[0];
            if (file && file.size > 10 * 1024 * 1024) { // 10MB limit
                alert('File too large! Maximum size is 10MB.');
                this.value = '';
            }
        });
    }
});