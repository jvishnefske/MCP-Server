from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_user, logout_user
from flask_mail import Message
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func, or_

from mcp import db, mail
from mcp.auth import current_user, login_required
from mcp.auth.forms import ChangePasswordForm, ForgotPasswordForm, LoginForm, ResetPasswordForm
from mcp.auth.redirects import is_safe_redirect
from mcp.users.models import User

auth = Blueprint("user", __name__, template_folder="templates")

RESET_SALT = "mcp-password-reset"
HOME_ENDPOINT = "main.home"
LOGIN_ENDPOINT = "user.login"


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=RESET_SALT)


def make_reset_token(user):
    # The hash fragment makes a token single-use: it stops verifying once the password changes.
    return _serializer().dumps({"user_id": user.id, "pw": user.password[-16:]})


def load_reset_token(token):
    try:
        data = _serializer().loads(token, max_age=current_app.config["PASSWORD_RESET_MAX_AGE"])
    except BadSignature:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("user_id"), int):
        return None
    user = db.session.get(User, data["user_id"])
    if user is None or user.password[-16:] != data.get("pw"):
        return None
    return user


def _find_user(username_or_email):
    value = username_or_email.strip()
    return User.query.filter(or_(User.username == value,
                                 func.lower(User.email) == value.lower())).first()


def _render_login(form):
    return render_template("auth/login.html", title="Sign in", form=form)


@auth.get("/login")
def login():
    if current_user.is_authenticated:
        return redirect(url_for(HOME_ENDPOINT))
    return _render_login(LoginForm())


@auth.post("/login")
def login_submit():
    form = LoginForm()
    if form.validate_on_submit():
        user = _find_user(form.username.data)
        if user is not None and user.check_password(form.password.data) \
                and login_user(user, remember=form.remember_me.data):
            target = request.args.get("next")
            return redirect(target if is_safe_redirect(target) else url_for(HOME_ENDPOINT))
        flash("Incorrect username/email and/or password.", "error")
    return _render_login(form)


@auth.get("/logout")
def logout():
    logout_user()
    flash("You have signed out successfully.", "success")
    return redirect(url_for(HOME_ENDPOINT))


@auth.get("/register")
def register():
    flash("Accounts are created from Wild Apricot membership records; ask an administrator for access.", "info")
    return redirect(url_for(LOGIN_ENDPOINT))


@auth.get("/user/edit_user_profile")
@login_required
def edit_user_profile():
    return redirect(url_for("users.account"))


@auth.get("/user/change-password")
@login_required
def change_password():
    return render_template("auth/change_password.html", title="Change password", form=ChangePasswordForm())


@auth.post("/user/change-password")
@login_required
def change_password_submit():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.old_password.data):
            form.old_password.errors.append("Old password is incorrect.")
        else:
            current_user.set_password(form.new_password.data)
            db.session.commit()
            flash("Your password has been changed.", "success")
            return redirect(url_for("users.account"))
    return render_template("auth/change_password.html", title="Change password", form=form)


@auth.get("/user/forgot-password")
def forgot_password():
    return render_template("auth/forgot_password.html", title="Forgot password", form=ForgotPasswordForm())


@auth.post("/user/forgot-password")
def forgot_password_submit():
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter(func.lower(User.email) == form.email.data.strip().lower()).first()
        if user is not None:
            link = url_for("user.reset_password", token=make_reset_token(user), _external=True)
            app_name = current_app.config.get("APP_NAME", "MCP")
            msg = Message(subject=f"{app_name} - Reset password", recipients=[user.email],
                          body=render_template("auth/reset_password_email.txt", link=link, app_name=app_name))
            mail.send(msg)
        # Same answer whether or not the address is known, so accounts can't be enumerated.
        flash("If that address belongs to an account, a reset email is on its way.", "info")
        return redirect(url_for(LOGIN_ENDPOINT))
    return render_template("auth/forgot_password.html", title="Forgot password", form=form)


def _reset_user_or_redirect(token):
    user = load_reset_token(token)
    if user is None:
        flash("Your reset password token is invalid or has expired.", "error")
    return user


@auth.get("/user/reset-password/<token>")
def reset_password(token):
    if _reset_user_or_redirect(token) is None:
        return redirect(url_for("user.forgot_password"))
    return render_template("auth/reset_password.html", title="Reset password", form=ResetPasswordForm())


@auth.post("/user/reset-password/<token>")
def reset_password_submit(token):
    user = _reset_user_or_redirect(token)
    if user is None:
        return redirect(url_for("user.forgot_password"))
    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.new_password.data)
        db.session.commit()
        flash("Your password has been reset; please sign in.", "success")
        return redirect(url_for(LOGIN_ENDPOINT))
    return render_template("auth/reset_password.html", title="Reset password", form=form)
