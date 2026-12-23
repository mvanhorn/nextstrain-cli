import pytest
from nextstrain.cli.errors import UserError
from nextstrain.cli.runner import singularity
from unittest.mock import MagicMock

OLD_IMAGE = "docker://nextstrain/base:build-20261119T183233Z"
NEW_IMAGE = "docker://nextstrain/base:build-20261223T210407Z"

# Stand-ins which don't run containers but still exit successfully, as seen on
# HPC systems when the module for Singularity isn't loaded.
HINT_ON_STDOUT = "echo \"Don't forget to load the Singularity module: ml Singularity\""
HINT_ON_STDERR = HINT_ON_STDOUT + " >&2"

WORKING = """
case "$1" in
    version) echo 3.11.1-bionic;;
    build)   : > "$2";;
esac
"""

each_unusable = pytest.mark.parametrize("script", [None, HINT_ON_STDOUT, HINT_ON_STDERR])


@pytest.fixture
def install(tmp_path, monkeypatch):
    """
    Function to install a *script* as the only ``singularity`` on the path.
    """
    def clear_caches():
        singularity.singularity_version.cache_clear()
        singularity.singularity_version_at_least.cache_clear()

    def install(script):
        bin = tmp_path / "bin"
        bin.mkdir()

        if script is not None:
            (bin / "singularity").write_text(f"#!/bin/sh\n{script}\n")
            (bin / "singularity").chmod(0o755)

        monkeypatch.setenv("PATH", str(bin))
        clear_caches()

    yield install
    clear_caches()


@pytest.fixture
def old_image(tmp_path, monkeypatch):
    """
    Path of an existing local image for which there's a newer version.
    """
    monkeypatch.setattr(singularity, "IMAGES", tmp_path / "images")
    monkeypatch.setattr(singularity, "DEFAULT_IMAGE", OLD_IMAGE)
    monkeypatch.setattr(singularity, "latest_build_image", lambda image: NEW_IMAGE)
    monkeypatch.setattr(singularity, "config", MagicMock())

    # Otherwise a run() that gets this far would replace the test process.
    monkeypatch.setattr(singularity, "exec_or_return", MagicMock(return_value = 0))

    path = singularity.image_path(OLD_IMAGE)
    path.parent.mkdir(parents = True)
    path.touch()
    return path


@each_unusable
def pytest_update_keeps_image_without_singularity(script, install, old_image):
    install(script)

    with pytest.raises(UserError, match = "version of Singularity"):
        singularity.update()

    assert old_image.exists()
    singularity.config.set.assert_not_called()


@each_unusable
def pytest_forced_setup_keeps_image_without_singularity(script, install, old_image):
    install(script)

    with pytest.raises(UserError, match = "version of Singularity"):
        singularity.setup(force = True)

    assert old_image.exists()


@each_unusable
def pytest_run_fails_without_singularity(script, install, old_image):
    install(script)

    with pytest.raises(UserError, match = "version of Singularity"):
        singularity.run(MagicMock(image = OLD_IMAGE, volumes = []), ["true"])


def pytest_setup_dry_run_works_without_singularity(install, old_image):
    install(None)

    assert singularity.setup(dry_run = True, force = True)
    assert old_image.exists()


def pytest_update_replaces_image_with_singularity(install, old_image):
    install(WORKING)

    assert singularity.update()
    assert singularity.image_path(NEW_IMAGE).exists()
    assert not old_image.exists()
