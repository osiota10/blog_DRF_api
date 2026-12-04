# Blog_DRF_api

This is an open-source Django Rest Framework API for building a powerful and flexible blogging platform.

## Features

- User authentication and authorization
- Create, update, and delete blog posts
- Categories, tags, and keywords for better organization
- Comments, likes, and shares to engage readers
- Media attachments for rich content
- Subscription system for email newsletters
- API endpoints for easy integration with frontend applications

## Installation and Usage

1. Clone the repository:
   ```
   https://github.com/osiota10/blog_DRF_api.git
   ```
2. Create and activate a virtual environment:
   ```
   python -m venv venv
   ```
   
   ```
    source venv/bin/activate (Linux/macOS)
   ```
   ```
    venv\Scripts\activate (Windows)
   ```
3. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
4. Run migrations:
   ```
   python manage.py makemigrations
   python manage.py migrate
   ```
5. Create a superuser:
   ```
   python manage.py createsuperuser
   ```
6. Start the development server:
   ```
   python manage.py runserver
   ```

## Background & Scheduled Task Architecture

This project handles asynchronous and scheduled tasks **without Celery, Redis, or an external message broker**, using Python's `concurrent.futures.ThreadPoolExecutor` and a database-backed Django management command:

1. **Immediate Social Broadcasts (`django-social-autoposter`)**:
   - `SocialBroadcastService.broadcast(..., async_dispatch=True)` creates a `SocialBroadcast` and `SocialPostLog` (`status='pending'`) records, then submits each platform's `_execute_publish()` call to `concurrent.futures.ThreadPoolExecutor(max_workers=min(len(tasks), 4))` so HTTP requests return immediately while up to 4 platforms publish concurrently.
   - Once `pending_count == 0`, `_execute_publish()` finalizes the broadcast status (`completed` or `failed`) and spawns a daemon `threading.Thread` running `cleanup_expired_temp_media()` to purge ephemeral uploads.
2. **Blog Auto-Posting (`django-drf-blog-api`)**:
   - On `Post` creation (`post_save`), `trigger_social_auto_post` submits `dispatch_social_posts(instance.id)` to `concurrent.futures.ThreadPoolExecutor(max_workers=3)`.
3. **Scheduled Broadcasts & Direct Messages**:
   - Future-dated items (`scheduled_at`) are stored in the database with `status='scheduled'` and no background thread is spawned until due.
   - Run the built-in management command periodically via cron, systemd timer, or container job runner:
     ```bash
     python manage.py process_scheduled_social_posts
     ```
4. **Operational Trade-offs**:
   - **Zero-broker simplicity**: No Redis/RabbitMQ/Celery workers to deploy or maintain.
   - **In-process execution**: Immediate `ThreadPoolExecutor` tasks run inside the web worker process, so a server restart mid-publish interrupts in-flight threads. Scheduled jobs (`scheduled_at`) are persisted in the database and survive restarts.

## Contributing

We welcome contributions from the community! To contribute to Your Blog API Name, follow these steps:

1. Fork the repository.
2. Create a new branch: `git checkout -b feature/your-feature-name`
3. Make your changes and commit: `git commit -m 'Add some feature'`
4. Push to the branch: `git push origin feature/your-feature-name`
5. Create a pull request.

Please ensure your code follows our coding conventions and includes tests.



