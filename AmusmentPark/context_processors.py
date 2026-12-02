def session_user(request):
    role = (request.session.get("role") or "").upper()
    return {
        "is_logged_in": bool(request.session.get("user_id")),
        "current_role": role,
        "role": role,
        "is_admin": role == "ADMIN",
        "username": request.session.get("username"),
    }
