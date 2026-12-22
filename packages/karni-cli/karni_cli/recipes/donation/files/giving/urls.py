"""The gift page: /give/ (config/urls.py includes it at path("give/")).

Move the page into the site app's own templates when the site has a design: what
makes it a gift page is the {% karni_gift %} tag, not this view.
"""

from django.urls import path

from giving import views

app_name = "giving"

urlpatterns = [
    path("", views.give, name="give"),
    path("other-ways/", views.other_ways, name="other_ways"),
]
