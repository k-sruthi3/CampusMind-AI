from django.shortcuts import render, redirect
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction

from .forms import RegisterForm, StudentProfileForm
from .models import StudentProfile


def register(request):

    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    if request.method == "POST":

        form = RegisterForm(request.POST)

        if form.is_valid():

            with transaction.atomic():

                user = form.save()

                StudentProfile.objects.create(
                    user=user
                )

            login(request, user)

            messages.success(
                request,
                "Registration successful! Complete your profile."
            )

            return redirect("accounts:profile")

    else:

        form = RegisterForm()

    return render(
        request,
        "accounts/register.html",
        {"form": form}
    )


@login_required
def dashboard(request):

    profile = StudentProfile.objects.filter(
        user=request.user
    ).first()

    context = {
        "profile": profile
    }

    return render(
        request,
        "accounts/dashboard.html",
        context
    )


@login_required
def profile(request):

    student_profile = StudentProfile.objects.filter(
        user=request.user
    ).first()

    if student_profile is None:

        student_profile = StudentProfile(
            user=request.user
        )

    if request.method == "POST":

        form = StudentProfileForm(
            request.POST,
            instance=student_profile
        )

        if form.is_valid():

            student = form.save(commit=False)

            student.user = request.user

            student.save()

            messages.success(
                request,
                "Profile updated successfully!"
            )

            return redirect("accounts:dashboard")

    else:

        form = StudentProfileForm(
            instance=student_profile
        )

    return render(
        request,
        "accounts/profile.html",
        {"form": form}
    )