#!/usr/bin/env python3
"""CI/CD actions for building, testing and releasing the ansible-base container image under src/.

Run as ./entrypoint <action> [argument].
"""

import os

import rsbt
from rsbt import action, bash, Util

REGISTRY_HOST = "docker.io"
REGISTRY_USER = "archmachina"
REGISTRY_IMAGE = f"{REGISTRY_HOST}/archmachina/ansible-base"

# BuildSession - tracks/parses the version for this build
bs = rsbt.BuildSession([f"0.1.0-rolling+{Util.git_sha()}"])

# ContainerSession - builds/pushes the image under src/
cs = rsbt.ContainerSession(REGISTRY_IMAGE, "src/Dockerfile", "src")

# TestingSession - runs the Dockerfile's "testing" stage via dfbar, with
# src/tests/entrypoint dispatching on the trailing "test" argument to run
# pytest
ts = rsbt.TestingSession([
    "dfbar -f ./src/Dockerfile -m test ./src test",
])

# LintingSession - lints the Dockerfile with hadolint, then runs its
# "testing" stage via dfbar, with src/tests/entrypoint's "lint" case running
# the Python linters there. This repo has no Python package of its own, so
# only black runs, against the tests.
ls = rsbt.LintingSession([
    "docker run --rm -i hadolint/hadolint < ./src/Dockerfile",
    "dfbar -f ./src/Dockerfile -m test ./src lint",
])


def push_image():
    """Log in to the registry and push every tag set on the image."""
    cs.login(REGISTRY_HOST, REGISTRY_USER, os.environ["REGISTRY_TOKEN"])
    cs.push()


@action
def build():
    """Build the container image, stamped with this build's version."""
    cs.build_args.append(f"VERSION={bs.v_full}")
    cs.build()


@action
def test():
    """Run the image's tests in its "testing" stage."""
    ts.run()


@action
def lint():
    """Run every linter for this repo."""
    ls.run()


@action
def clean():
    """Remove the locally built image."""
    bash(f"docker image rm {REGISTRY_IMAGE} --force", ignore_rc=True)


@action
def release():
    """Build, test and push the image, and create a GitHub release for version tags."""
    # Make sure we have a github version to base the release on
    ref = os.environ.get("GITHUB_REF", "")
    if ref == "":
        Util.fail("Missing github version reference")

    # A "v*" tag push is a real release: it updates the semver component
    # tags plus "latest", so "latest" always tracks the most recent release
    # rather than the most recent main commit. A push to main just refreshes
    # the "main" tag. Either way the image gets pushed.
    is_tag = ref.startswith("refs/tags/v")
    if is_tag:
        bs.update_version([ref])
        cs.tags = [
            "latest",
            bs.v_major,
            f"{bs.v_major}.{bs.v_minor}",
            f"{bs.v_major}.{bs.v_minor}.{bs.v_patch}",
        ]
    else:
        cs.tags = ["main"]

    build()
    test()
    push_image()

    if not is_tag:
        return

    # Create a github release for this tag. This repo is hosted on
    # github.com, so the release is created unconditionally.
    Util.github_release(
        bs.v_stripped,
        name=f"Version {bs.v_full}",
        prerelease=bs.v_is_prerelease,
        github_token=os.environ["GITHUB_TOKEN"],
        repo=os.environ["GITHUB_REPOSITORY"],
    )


# run_action will run the action and also control the exit of
# the process (i.e. does not return)
rsbt.configure_logging(debug=True)
rsbt.run_action()
