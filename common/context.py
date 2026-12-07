def navigation(request):
    """Unread messages, and how many suggestions an admin still has to review."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"unread_messages": 0, "pending_suggestions": 0}
    from messaging.models import Message
    from suggestions.models import Suggestion

    unread = Message.objects.filter(recipient=user, read_at__isnull=True).count()
    pending = 0
    if user.role == user.Role.ADMIN:
        pending = Suggestion.objects.filter(status=Suggestion.Status.PENDING).count()
    return {"unread_messages": unread, "pending_suggestions": pending}
