from django.shortcuts import render
from django.utils.text import slugify
from rest_framework import generics
from .models import *
from .serializer import *
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.authtoken.serializers import AuthTokenSerializer
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAuthenticatedOrReadOnly, BasePermission, SAFE_METHODS
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from rest_framework_simplejwt.authentication import JWTAuthentication
from .permissions import HasAutomationAPIKey, get_request_or_admin_user
from djoser.views import UserViewSet
from rest_framework.views import APIView
from rest_framework import status
from django.contrib.contenttypes.models import ContentType


class PostListView(generics.ListAPIView):  # Public users
    serializer_class = PostSerializer
    queryset = Post.objects.all().order_by('-pub_date')
    permission_classes = [AllowAny,]


class PostDetailView(generics.RetrieveAPIView):
    lookup_field = 'slug'
    queryset = Post.objects.all()
    serializer_class = PostSerializer
    permission_classes = [AllowAny,]


class CategoryView(generics.ListCreateAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticatedOrReadOnly,]

class TagView(generics.ListCreateAPIView):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [IsAuthenticatedOrReadOnly,]

from media_library.models import MediaAsset


class MagazineSeriesListView(generics.ListCreateAPIView):  # Public List; Authenticated or IsAuthenticatedOrReadOnly Create
    queryset = MagazineSeries.objects.all()
    serializer_class = MagazineSeriesSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def perform_create(self, serializer):
        cover_media_id = self.request.data.get('cover_media_id') or self.request.data.get('cover_media')
        cover_media = None
        if cover_media_id:
            try:
                cover_media = MediaAsset.objects.get(id=cover_media_id)
            except (MediaAsset.DoesNotExist, ValueError):
                pass
        if cover_media:
            serializer.save(cover_media=cover_media)
        else:
            serializer.save()


class MagazineSeriesDetailView(generics.RetrieveUpdateDestroyAPIView):  # Public GET; Authenticated PUT/PATCH/DELETE
    lookup_field = 'slug'
    queryset = MagazineSeries.objects.all()
    serializer_class = MagazineSeriesSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_object(self):
        queryset = self.filter_queryset(self.get_queryset())
        
        req_id = None
        if hasattr(self.request, 'data') and isinstance(self.request.data, dict):
            req_id = self.request.data.get('id')
        if not req_id and hasattr(self.request, 'query_params') and self.request.query_params:
            req_id = self.request.query_params.get('id')

        val = self.kwargs.get('slug') or self.kwargs.get('pk')

        # 1. Try URL parameter if numeric ID (e.g. /magazines/1)
        if val and str(val).isdigit():
            obj = queryset.filter(pk=val).first()
            if obj:
                self.check_object_permissions(self.request, obj)
                return obj

        # 2. Try ID from payload/query params if numeric
        if req_id and str(req_id).isdigit():
            obj = queryset.filter(pk=req_id).first()
            if obj:
                self.check_object_permissions(self.request, obj)
                return obj

        # 3. Try URL parameter as slug
        if val:
            obj = queryset.filter(slug=val).first()
            if obj:
                self.check_object_permissions(self.request, obj)
                return obj

        return super().get_object()

    def perform_update(self, serializer):
        cover_media_id = self.request.data.get('cover_media_id') or self.request.data.get('cover_media')
        cover_media = None
        if cover_media_id:
            try:
                cover_media = MediaAsset.objects.get(id=cover_media_id)
            except (MediaAsset.DoesNotExist, ValueError):
                pass
        if cover_media:
            serializer.save(cover_media=cover_media)
        else:
            serializer.save()



class IsSuperAdminOrOwnerOrReadOnly(BasePermission):
    """
    Custom permission for Author views:
    - GET, HEAD, OPTIONS: Public (AllowAny).
    - Write (POST, PUT, PATCH, DELETE):
        - Superusers (is_superuser / is_staff): Full CRUD control over any author.
        - Authenticated users: Allowed to update/edit their own profile.
    """
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return request.user and request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if request.user.is_superuser or request.user.is_staff:
            return True
        return obj.user == request.user


class AuthorListView(generics.ListCreateAPIView):  # Public GET list; Superadmin/Owner POST create
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer
    permission_classes = [IsSuperAdminOrOwnerOrReadOnly]

    def perform_create(self, serializer):
        user_id = self.request.data.get('user_id') or self.request.data.get('user')
        if self.request.user.is_superuser and user_id:
            from django.contrib.auth import get_user_model
            User = get_user_model()
            user_obj = User.objects.get(id=user_id)
            serializer.save(user=user_obj)
        else:
            serializer.save(user=self.request.user)


class AuthorDetailView(generics.RetrieveUpdateDestroyAPIView):  # Public GET; Owner or SuperAdmin PUT/PATCH/DELETE
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer
    permission_classes = [IsSuperAdminOrOwnerOrReadOnly]


class AuthorView(APIView):  # Profile Endpoint (Public GET / Authenticated Owner or SuperAdmin PUT/POST/DELETE)
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        author_id = request.query_params.get('id') or request.query_params.get('pk')
        if author_id:
            try:
                author_profile = Author.objects.get(id=author_id)
                serializer = AuthorSerializer(author_profile)
                return Response(serializer.data)
            except Author.DoesNotExist:
                return Response({'error': 'Author profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        if request.user and request.user.is_authenticated:
            author_profile, _ = Author.objects.get_or_create(user=request.user)
            serializer = AuthorSerializer(author_profile)
            return Response(serializer.data)

        authors = Author.objects.all()
        serializer = AuthorSerializer(authors, many=True)
        return Response(serializer.data)

    def post(self, request, *args, **kwargs):
        if not (request.user and request.user.is_authenticated):
            return Response({'error': 'Authentication required.'}, status=status.HTTP_401_UNAUTHORIZED)

        author_id = request.data.get('id') or request.data.get('author_id')
        if request.user.is_superuser and author_id:
            try:
                author_profile = Author.objects.get(id=author_id)
            except Author.DoesNotExist:
                return Response({'error': 'Author profile not found.'}, status=status.HTTP_404_NOT_FOUND)
            created = False
        else:
            author_profile, created = Author.objects.get_or_create(user=request.user)

        role = request.data.get('role', author_profile.role)
        bio = request.data.get('bio', author_profile.bio)

        author_profile.role = role
        author_profile.bio = bio
        author_profile.save()

        serializer = AuthorSerializer(author_profile)
        return Response(serializer.data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    def put(self, request, *args, **kwargs):
        return self.post(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        if not (request.user and request.user.is_authenticated):
            return Response({'error': 'Authentication required.'}, status=status.HTTP_401_UNAUTHORIZED)

        author_id = request.data.get('id') or request.data.get('author_id')
        if request.user.is_superuser and author_id:
            try:
                author_profile = Author.objects.get(id=author_id)
            except Author.DoesNotExist:
                return Response({'error': 'Author profile not found.'}, status=status.HTTP_404_NOT_FOUND)
        else:
            try:
                author_profile = Author.objects.get(user=request.user)
            except Author.DoesNotExist:
                return Response({'error': 'Author profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        author_profile.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PostView(APIView):  # Authors, Admins & n8n Automation API Key
    permission_classes = [IsAuthenticated | HasAutomationAPIKey]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _get_effective_user(self, request):
        return get_request_or_admin_user(request)

    def _parse_bool(self, value, default=True):
        if value is None or value == "":
            return default
        if isinstance(value, bool):
            return value
        s = str(value).strip().lower()
        if s in ('false', '0', 'no', 'off'):
            return False
        if s in ('true', '1', 'yes', 'on'):
            return True
        return default

    def _resolve_category(self, raw_value):
        """
        Resiliently resolves a Category by numeric ID, case-insensitive slug/name,
        or auto-creates it (defaulting to 'Tech News' when omitted/blank).
        """
        value = str(raw_value).strip() if raw_value is not None else ""
        if not value:
            value = "Tech News"

        has_slug = any(f.name == "slug" for f in Category._meta.get_fields())
        target_slug = slugify(value)

        # 1. Numeric ID lookup
        if value.isdigit():
            cat = Category.objects.filter(id=int(value)).first()
            if cat:
                return cat

        # 2. Case-insensitive lookup by slug or name
        if has_slug and target_slug:
            cat = Category.objects.filter(slug__iexact=target_slug).first()
            if cat:
                return cat

        cat = Category.objects.filter(name__iexact=value).first()
        if cat:
            return cat

        # 3. Auto-create when no match exists (respecting max_length=50 on Category.name)
        display_name = value.title()[:50]
        if has_slug:
            cat, _ = Category.objects.get_or_create(
                slug=(target_slug or slugify(display_name))[:50],
                defaults={"name": display_name},
            )
            return cat

        cat, _ = Category.objects.get_or_create(name=display_name)
        return cat

    def get(self, request, *args, **kwargs):
        effective_user = self._get_effective_user(request)
        if not effective_user:
            return Response({'error': 'No admin/owner user available.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        if effective_user.is_superuser or effective_user.is_staff:
            posts = Post.objects.all().order_by('-pub_date')
        else:
            author_profile, _ = Author.objects.get_or_create(user=effective_user)
            posts = Post.objects.filter(author=author_profile).order_by('-pub_date')
        serializer = PostSerializer(posts, many=True)
        return Response(serializer.data)

    def put(self, request, *args, **kwargs):
        post_id = request.data.get('id')
        if not post_id:
            return Response({'error': 'Post ID is required.'}, status=400)

        effective_user = self._get_effective_user(request)
        if not effective_user:
            return Response({'error': 'No admin/owner user available.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        author_profile, _ = Author.objects.get_or_create(user=effective_user)

        try:
            if effective_user.is_superuser or effective_user.is_staff:
                post = Post.objects.get(id=post_id)
            else:
                post = Post.objects.get(id=post_id, author=author_profile)
        except Post.DoesNotExist:
            return Response({'error': 'Post not found.'}, status=404)

        title = request.data.get('title', post.title)
        content = request.data.get('content', post.content)
        excerpt = request.data.get('excerpt', post.excerpt)
        read_time = request.data.get('read_time') or request.data.get('readTime') or post.read_time
        featured_media_id = request.data.get('featured_media_id') or request.data.get('featured_media')
        featured_image_url = request.data.get('featured_image_url') or (
            request.data.get('featured_image') if isinstance(request.data.get('featured_image'), str) else None
        )
        uploaded_image = (
            request.FILES.get('featured_image')
            or request.FILES.get('featured_media')
            or request.FILES.get('image')
            or request.FILES.get('file')
        )
        featured_image_url_caption = request.data.get('featured_image_url_caption', post.featured_image_url_caption)
        magazine_series_id = request.data.get('magazine_series_id') or request.data.get('magazine_series')
        category_id = request.data.get('category')
        slug = request.data.get('slug')
        author_id = request.data.get('author_id') or request.data.get('author')

        pub_date = request.data.get('pub_date')
        if pub_date:
            post.pub_date = pub_date

        if slug:
            post.slug = slug

        if category_id is not None and str(category_id).strip() != "":
            post.category = self._resolve_category(category_id)

        if (effective_user.is_superuser or effective_user.is_staff) and author_id:
            try:
                post.author = Author.objects.get(id=author_id)
            except Author.DoesNotExist:
                pass

        if magazine_series_id:
            try:
                post.magazine_series = MagazineSeries.objects.get(id=magazine_series_id)
            except MagazineSeries.DoesNotExist:
                pass
        elif magazine_series_id is None and 'magazine_series_id' in request.data:
            post.magazine_series = None

        if uploaded_image:
            post.featured_media = MediaAsset.objects.create(
                title=title or getattr(uploaded_image, 'name', 'Featured Image'),
                file=uploaded_image,
                uploaded_by=effective_user,
            )
            post.featured_image_url = None
        elif featured_media_id and str(featured_media_id).isdigit():
            try:
                post.featured_media = MediaAsset.objects.get(id=featured_media_id)
            except MediaAsset.DoesNotExist:
                pass
        elif featured_image_url:
            post.featured_image_url = featured_image_url
            post.featured_media = None

        post.title = title
        post.content = content
        post.excerpt = excerpt
        post.read_time = read_time
        post.featured_image_url_caption = featured_image_url_caption
        if 'post_to_social' in request.data:
            post.post_to_social = self._parse_bool(request.data.get('post_to_social'), default=post.post_to_social)
        post.save()

        serializer = PostSerializer(post)
        return Response(serializer.data, status=200)

    def post(self, request, *args, **kwargs):
        title = request.data.get('title')
        content = request.data.get('content')
        category_id = request.data.get('category')
        excerpt = request.data.get('excerpt', '')
        read_time = request.data.get('read_time') or request.data.get('readTime') or 0
        pub_date = request.data.get('pub_date')
        slug = request.data.get('slug')
        featured_media_id = request.data.get('featured_media_id') or request.data.get('featured_media')
        featured_image_url = request.data.get('featured_image_url') or (
            request.data.get('featured_image') if isinstance(request.data.get('featured_image'), str) else None
        )
        uploaded_image = (
            request.FILES.get('featured_image')
            or request.FILES.get('featured_media')
            or request.FILES.get('image')
            or request.FILES.get('file')
        )
        featured_image_url_caption = request.data.get('featured_image_url_caption', '')
        magazine_series_id = request.data.get('magazine_series_id') or request.data.get('magazine_series')
        author_id = request.data.get('author_id') or request.data.get('author')
        post_to_social = self._parse_bool(request.data.get('post_to_social'), default=True)

        if not title or not content:
            return Response({'error': 'Title and Content are required fields.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            effective_user = self._get_effective_user(request)
            if not effective_user:
                return Response({'error': 'No admin/owner user available.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            category = self._resolve_category(category_id)

            if (effective_user.is_superuser or effective_user.is_staff) and author_id:
                try:
                    author_profile = Author.objects.get(id=author_id)
                except Author.DoesNotExist:
                    author_profile, _ = Author.objects.get_or_create(user=effective_user)
            else:
                author_profile, _ = Author.objects.get_or_create(user=effective_user)

            featured_media = None
            if uploaded_image:
                featured_media = MediaAsset.objects.create(
                    title=title or getattr(uploaded_image, 'name', 'Featured Image'),
                    file=uploaded_image,
                    uploaded_by=effective_user,
                )
            elif featured_media_id and str(featured_media_id).isdigit():
                try:
                    featured_media = MediaAsset.objects.get(id=featured_media_id)
                except MediaAsset.DoesNotExist:
                    pass

            magazine_series = None
            if magazine_series_id:
                try:
                    magazine_series = MagazineSeries.objects.get(id=magazine_series_id)
                except MagazineSeries.DoesNotExist:
                    pass

            create_kwargs = {
                'author': author_profile, 'title': title, 'content': content, 'category': category,
                'excerpt': excerpt, 'read_time': read_time, 'featured_media': featured_media,
                'featured_image_url': featured_image_url if not featured_media else None,
                'featured_image_url_caption': featured_image_url_caption,
                'magazine_series': magazine_series,
                'post_to_social': post_to_social,
            }
            if slug:
                create_kwargs['slug'] = slug
            if pub_date:
                create_kwargs['pub_date'] = pub_date

            post = Post.objects.create(**create_kwargs)

            serializer = PostSerializer(post)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def delete(self, request, *args, **kwargs):
        post_id = request.data.get('id')
        effective_user = self._get_effective_user(request)
        if not effective_user:
            return Response({'error': 'No admin/owner user available.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        author_profile, _ = Author.objects.get_or_create(user=effective_user)
        try:
            if effective_user.is_superuser or effective_user.is_staff:
                post = Post.objects.get(id=post_id)
            else:
                post = Post.objects.get(id=post_id, author=author_profile)
            post.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Post.DoesNotExist:
            return Response({'error': 'Post not found'}, status=status.HTTP_404_NOT_FOUND)


class CommentListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        # Get the post_id from query parameters
        post_id = request.GET.get('post_id')
        if not post_id:
            return Response({"error": "Missing 'post_id' query parameter."}, status=400)

        # Validate if the post exists
        try:
            post = Post.objects.get(id=post_id)
        except Post.DoesNotExist:
            return Response({"error": "Post not found."}, status=404)

        # Fetch comments for the post
        comments = Comment.objects.filter(post=post, parent=None)
        serializer = CommentSerializer(comments, many=True)
        return Response(serializer.data)


class CommentView(APIView):
    permission_classes = [IsAuthenticated,]

    def put(self, request, *args, **kwargs):
        pass

    def post(self, request, *args, **kwargs):
        comment = request.data.get('comment')
        post_id = request.data.get('post')
        parent_comment_id = request.data.get('parent_comment')

        if not comment or not post_id:
            return Response({'error': 'Comment and Post_ID are required fields.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            post = Post.objects.get(id=post_id)

            if parent_comment_id:
                parent_comment = Comment.objects.get(id=parent_comment_id)
                comment = Comment.objects.create(
                    user=request.user, comment=comment, post=post, parent=parent_comment)
            else:
                comment = Comment.objects.create(
                    user=request.user, comment=comment, post=post)

            serializer = CommentSerializer(comment)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def delete(self, request, *args, **kwargs):
        pass


class LikeView(APIView):
    permission_classes = [IsAuthenticated,]

    def get(self, request, *args, **kwargs):
        content_type = request.query_params.get('content_type')
        object_id = request.query_params.get('object_id')

        if not content_type or not object_id:
            return Response({'error': 'content_type and object_id are required fields.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            content_type = ContentType.objects.get(model=content_type)
        except ContentType.DoesNotExist:
            return Response({'error': 'Invalid content_type.'}, status=status.HTTP_400_BAD_REQUEST)

        # Check if the user has liked the object
        liked = Like.objects.filter(
            user=request.user,
            content_type=content_type,
            object_id=object_id
        ).exists()

        return Response({'liked': liked}, status=status.HTTP_200_OK)

    def post(self, request, *args, **kwargs):
        content_type = request.data.get('content_type')
        object_id = request.data.get('object_id')

        if not content_type or not object_id:
            return Response({'error': 'content_type and object_id are required fields.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            content_type = ContentType.objects.get(model=content_type)
        except ContentType.DoesNotExist:
            return Response({'error': 'Invalid content_type.'}, status=status.HTTP_400_BAD_REQUEST)

        like, created = Like.objects.get_or_create(
            user=request.user,
            content_type=content_type,
            object_id=object_id
        )

        if created:
            return Response({'message': 'Liked successfully.'}, status=status.HTTP_201_CREATED)
        else:
            like.delete()
            return Response({'message': 'Unliked successfully.'}, status=status.HTTP_200_OK)


class TotalLikesView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        content_type = request.query_params.get('content_type')
        object_id = request.query_params.get('object_id')

        if not content_type or not object_id:
            return Response({'error': 'content_type and object_id are required fields.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            content_type = ContentType.objects.get(model=content_type)
        except ContentType.DoesNotExist:
            return Response({'error': 'Invalid content_type.'}, status=status.HTTP_400_BAD_REQUEST)

        total_likes = Like.objects.filter(
            content_type=content_type,
            object_id=object_id
        ).count()

        return Response({'total_likes': total_likes}, status=status.HTTP_200_OK)


class SocialPlatformConfigView(generics.ListCreateAPIView):
    queryset = SocialPlatformConfig.objects.all()
    serializer_class = SocialPlatformConfigSerializer
    permission_classes = [IsAuthenticated]


class SocialPlatformConfigDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = SocialPlatformConfig.objects.all()
    serializer_class = SocialPlatformConfigSerializer
    permission_classes = [IsAuthenticated]


class SocialPostLogView(generics.ListAPIView):
    queryset = SocialPostLog.objects.all()
    serializer_class = SocialPostLogSerializer
    permission_classes = [IsAuthenticated | HasAutomationAPIKey]
