from django.urls import path

from . import views

urlpatterns = [
    path("family/", views.family, name="family"),
    path("family/invite/<uuid:token>/", views.accept_invitation, name="accept_invitation"),
    path("workspace/<int:workspace_id>/switch/", views.switch_workspace, name="switch_workspace"),
]