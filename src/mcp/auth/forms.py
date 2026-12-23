from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError

# bcrypt only looks at the first 72 bytes of a password; longer ones are refused
# instead of being silently truncated.
BCRYPT_MAX_BYTES = 72


def password_fits_bcrypt(_form, field):
    if field.data and len(field.data.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValidationError(f"Passwords are limited to {BCRYPT_MAX_BYTES} bytes.")


NEW_PASSWORD_VALIDATORS = [DataRequired(), Length(min=8), password_fits_bcrypt]


class LoginForm(FlaskForm):
    username = StringField("Username or Email", validators=[DataRequired(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), password_fits_bcrypt])
    remember_me = BooleanField("Remember me")
    submit = SubmitField("Sign in")


class ForgotPasswordForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    submit = SubmitField("Send reset email")


class ResetPasswordForm(FlaskForm):
    new_password = PasswordField("New Password", validators=NEW_PASSWORD_VALIDATORS)
    retype_password = PasswordField("Retype New Password",
                                    validators=[DataRequired(), EqualTo("new_password", "Passwords do not match")])
    submit = SubmitField("Change password")


class ChangePasswordForm(ResetPasswordForm):
    old_password = PasswordField("Old Password", validators=[DataRequired(), password_fits_bcrypt])
