from functools import wraps
from flask import jsonify
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
from .models import User

def current_user():
    identity = get_jwt_identity()
    return User.query.get(int(identity)) if identity else None

def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            user = current_user()
            if not user or not user.is_active:
                return jsonify(error="Account is inactive or unavailable"), 401
            if user.role not in roles:
                return jsonify(error="You do not have permission to perform this action"), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator
