
# test_BUILD_OPTS --build-arg use_image=testing
ARG use_image=base

################
# Base image
FROM python:3.15.3-slim-trixie AS base

# Work directory
RUN mkdir -p /work/bin && chmod 777 /work
WORKDIR /work
ENV HOME=/work

# Install any OS packages. These aren't version-pinned: an exact Debian
# version stops being installable once a newer one replaces it in the
# archive, and Renovate doesn't track apt versions.
ARG DEBIAN_FRONTEND=noninteractive
# hadolint ignore=DL3008
RUN apt-get update && \
    apt-get install -yq --no-install-recommends sshpass openssh-client curl gpg && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Create local user account
RUN groupadd -g 1000 -r user && \
  useradd -u 1000 -g 1000 -d /work user
USER 1000:1000

# Set up python venv. pip itself is pinned in requirements.txt, where
# Renovate can bump it, and gets upgraded by the install below.
RUN python3 -m venv /work/env
ENV PATH="/work/env/bin:/work/bin:$PATH"

# Install any python packages
COPY requirements.txt /work/
RUN python3 -m pip install --no-cache-dir -r /work/requirements.txt && \
    rm -f /work/requirements.txt

COPY entrypoint /work/bin/entrypoint
ENTRYPOINT [ "/work/bin/entrypoint" ]

################
# Testing image
FROM base AS testing

COPY tests/requirements.txt /work/test-requirements.txt
RUN python3 -m pip install --no-cache-dir -r /work/test-requirements.txt && \
    rm -f /work/test-requirements.txt

COPY tests /work/tests
COPY pyproject.toml /work/pyproject.toml

COPY tests/entrypoint /work/bin/test-entrypoint
ENTRYPOINT [ "/work/bin/test-entrypoint" ]

################
# Final image
FROM ${use_image}

# Copy scripts/files
RUN mkdir -p /work/.ansible/roles /work/.ansible/collections
COPY files/bin/* /work/bin/
COPY files/ansible.cfg /work/

# Save build version
ARG VERSION
RUN echo "${VERSION}" > /work/build_version.txt && \
    date --iso-8601=seconds > /work/build_date.txt
