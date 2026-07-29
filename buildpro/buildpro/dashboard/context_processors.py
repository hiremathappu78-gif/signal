def notifications_processor(request):
    """Makes unread notification count available in every template (used by the sidebar bell icon)."""
    if request.user.is_authenticated:
        unread_count = request.user.notifications.filter(is_read=False).count()
        return {'unread_notifications_count': unread_count}
    return {'unread_notifications_count': 0}
