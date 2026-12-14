from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import SupportThread, ThreadMessage
from catalog import views as catalog
from catalog.models import Answer, Notice, PinnedThread, PostDetails, Reaction, Wallpaper


def support(request):
    username = request.session.get('username')
    profile_picture_url = '/static/images/dpfp.png'
    if username:
        profile_picture_url = f'/profile-picture/{username}'

    query = request.GET.get('q', '')
    category = request.GET.get('category', '')
    status = request.GET.get('status', '')

    threads = SupportThread.objects.all().order_by('-created_at')

    # Apply filters
    if query:
        threads = threads.filter(
            Q(title__icontains=query) |
            Q(messages__content__icontains=query)
        ).distinct()
    if category:
        threads = threads.filter(category=category)
    if status:
        threads = threads.filter(status=status)

    if request.GET.get('order') == 'active':
        from django.db.models import Max
        threads = threads.annotate(last_reply=Max('messages__created_at')).order_by('-last_reply')
    from django.db.models import Exists, OuterRef
    threads = threads.annotate(pinned=Exists(PinnedThread.objects.filter(thread_id=OuterRef("pk"))))
    order = "-last_reply" if request.GET.get("order") == "active" else "-created_at"
    threads = threads.order_by("-pinned", order, "-pk")
    # Pagination
    paginator = Paginator(threads, 10)
    page = request.GET.get('page')
    threads = paginator.get_page(page)

    return render(request, 'support.html', {
        'threads': threads,
        'query': query,
        'category': category,
        'status': status,
        'username': username,
        'profile_picture_url': profile_picture_url
    })

def attach_post(request, message):
    image_id = request.POST.get('image')
    parent_id = request.POST.get('parent')
    if image_id or parent_id:
        wall = get_object_or_404(Wallpaper, pk=image_id, public=True,
                                 owner=request.session['username']) if image_id else None
        parent = get_object_or_404(message.thread.messages, pk=parent_id) if parent_id else None
        PostDetails.objects.create(message_id=message.pk, image=wall, parent_id=parent.pk if parent else None)


@transaction.atomic
def thread_detail(request, thread_id):
    username = request.session.get('username')
    profile_picture_url = '/static/images/dpfp.png'
    if username:
        profile_picture_url = f'/profile-picture/{username}'

    thread = get_object_or_404(SupportThread, id=thread_id)
    messages = list(thread.messages.all().order_by('created_at'))
    answer = Answer.objects.filter(thread_id=thread.id).first()
    from django.db.models import Count
    votes = dict(Reaction.objects.filter(message_id__in=[m.id for m in messages])
                 .values_list('message_id').annotate(total=Count('id')))
    extras = PostDetails.objects.select_related('image').in_bulk([m.pk for m in messages], field_name='message_id')
    for message in messages:
        message.extra = extras.get(message.pk)
        message.votes = votes.get(message.id, 0)
        message.accepted = answer and message.id == answer.message_id

    if request.method == 'POST' and not username:
        return JsonResponse({'error': 'login_required'}, status=401)

    if request.method == 'POST':
        if request.POST.get('vote') or request.POST.get('answer'):
            message = get_object_or_404(thread.messages, pk=request.POST.get('vote') or request.POST.get('answer'))
            if request.POST.get('vote'):
                reaction, new = Reaction.objects.get_or_create(user=username, message_id=message.id)
                if not new:
                    reaction.delete()
            elif thread.author_username == username:
                Answer.objects.update_or_create(thread_id=thread.id, defaults={'message_id':message.id})
                thread.status = 'resolved'
                thread.save(update_fields=['status'])
            return redirect('thread_detail', thread_id=thread.id)
        content = request.POST.get('content')
        if content:
            if thread.author_username != username:
                Notice.objects.create(user=thread.author_username, text=f'{username} replied to {thread.title}', link=request.path)
            # Check if user is admin (you'll need to implement this logic)
            is_admin = False  # Add your admin check logic here

            post = ThreadMessage.objects.create(
                thread=thread,
                author_username=username,
                content=content,
                is_admin_reply=is_admin
            )
            attach_post(request, post)
            return redirect('thread_detail', thread_id=thread_id)

    return render(request, 'thread_detail.html', {
        'thread': thread,
        'messages': messages,
        'attachments': Wallpaper.objects.filter(public=True, owner=username),
        'username': username,
        'profile_picture_url': profile_picture_url
    })

@transaction.atomic
def create_thread(request):
    username = request.session.get('username')
    if not username:
        return redirect('signin')

    if request.method == 'POST':
        title = request.POST.get('title')
        content = request.POST.get('content')
        category = request.POST.get('category')

        thread = SupportThread.objects.create(
            title=title,
            author_username=username,
            category=category
        )
        post = ThreadMessage.objects.create(
            thread=thread,
            author_username=username,
            content=content
        )
        attach_post(request, post)
        return redirect('thread_detail', thread_id=thread.id)

    return render(request, 'create_thread.html', dict(**catalog.context(request),
                  attachments=Wallpaper.objects.filter(public=True, owner=username)))

def change_thread_status(request, thread_id, new_status):
    username = request.session.get('username')
    if not username:
        return redirect('signin')

    thread = get_object_or_404(SupportThread, id=thread_id)

    # Check if user is thread owner or admin
    is_admin = False  # Add your admin check logic here
    if username == thread.author_username or is_admin:
        if new_status in ['open', 'resolved', 'closed']:
            thread.status = new_status
            thread.save()
            messages.success(request, f'Thread status updated to {new_status}')
    else:
        messages.error(request, "You don't have permission to change thread status.")

    return redirect('thread_detail', thread_id=thread_id)

def delete_thread(request, thread_id):
    username = request.session.get('username')
    if request.method != 'POST':
        return redirect('support')

    if not username:
        messages.error(request, 'You must be logged in to perform this action.')
        return redirect('signin')

    thread = get_object_or_404(SupportThread, id=thread_id)

    # Only the author can delete their thread
    if thread.author_username != username:
        messages.error(request, "You don't have permission to delete this thread.")
        return redirect('thread_detail', thread_id=thread_id)

    # Delete the thread (cascade will remove messages)
    thread.delete()
    messages.success(request, 'Thread deleted successfully.')
    return redirect('support')
