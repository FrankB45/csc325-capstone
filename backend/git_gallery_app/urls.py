# Add API routes here. They are served under /api/.

from django.urls import path
from .views import ( 
    hello_world, 
    get_repository, 
    check_repository_compatibility, 
    get_commits, 
    get_page_commits,
    select_visual_commits_view,
    create_analysis, 
    create_page_analysis,
    get_project, 
    get_capture_image, 
    get_projects,
    create_comparison,
    get_comparison,
    retry_comparison_view, 
    create_commit_grouping,
    )

urlpatterns = [
    path("hello/", hello_world, name="hello-world"),
    path("repo/info/", get_repository, name="get-repository-info"),
    path("repo/commits/", get_commits, name="get-repository-commits"),
    path("repo/page-commits/", get_page_commits, name="get-page-commits"),
    path("repo/visual-commits/", select_visual_commits_view, name="select-visual-commits"),
    path("analyses/", create_analysis, name="create-analysis"),
    path("jobs/<str:job_id>/pages/", create_page_analysis, name="create-page-analysis"),
    path("projects/<str:project_id>/", get_project, name="get-project"),
    path(
        "jobs/<str:job_id>/captures/<int:position>/image/",
        get_capture_image,
        name="get-capture-image",
    ),
    path(
        "repo/compatibility/",
        check_repository_compatibility,
        name="check-repository-compatibility",
    ),
    path("projects/", get_projects, name="get-projects"),
        path(
        "jobs/<str:job_id>/comparisons/",
        create_comparison,
        name="create-comparison",
    ),
        path(
            "jobs/<str:job_id>/groups/",
            create_commit_grouping,
            name="create-commit-grouping",
        ),
    path(
        "comparisons/<str:comparison_id>/",
        get_comparison,
        name="get-comparison",
    ),
    path(
        "comparisons/<str:comparison_id>/retry/",
        retry_comparison_view,
        name="retry-comparison",
    ),
]
