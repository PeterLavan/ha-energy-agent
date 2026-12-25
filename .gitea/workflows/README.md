# No workflows on Gitea

Gitea only keeps a copy of this repository. The checks run on GitHub.

Do not delete this folder: Gitea uses the first workflow folder it finds, so
without it Gitea would pick up `.github/workflows` and queue jobs that no
runner takes.
