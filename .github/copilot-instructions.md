# Workflow

The environment variable `DEPS_IMAGE` contains the Docker image with all dependencies pre-installed.
**All project code and tests MUST run inside this container:**

```bash
docker run --rm -v "$(pwd):/repo" -w /repo "$DEPS_IMAGE" python3 -m pytest tests/test_basic.py::test_provide_automatic_options_method_disable tests/test_basic.py::test_url_mapping tests/test_views.py::test_provide_automatic_options_method_disable -xvs
```

Do NOT `pip install` on the host — the container already has everything.
Make sure all tests passed after making changes.
