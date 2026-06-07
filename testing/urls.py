from django.urls import path
from . import views as testing_views
from users import views as users_views

urlpatterns = [
    path('', testing_views.test_list, name='test_list'),
    path('test/<int:test_id>/warning/', testing_views.test_warning, name='test_warning'),
    path('test/<int:test_id>/start/', testing_views.take_test, name='take_test'),
    path('test/<uuid:session_id>/submit/', testing_views.submit_test, name='submit_test'),
    path('results/<uuid:result_id>/', testing_views.view_results, name='view_results'),
    path('my-results/', testing_views.my_results, name='my_results'),
    path('test/log-violation/', testing_views.log_violation, name='log_violation'),

    path('tests/<int:test_id>/edit/', users_views.edit_test, name='edit_test'),
    path('tests/<int:test_id>/delete/', users_views.delete_test, name='delete_test'),
]