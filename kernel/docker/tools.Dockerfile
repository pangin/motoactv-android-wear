# General tools: fetching sources, unpacking donor images, inspecting ARM binaries.
# A current Debian, because old distributions can no longer talk TLS to today's git hosts.
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      git curl ca-certificates python3 unzip zip cpio xz-utils lz4 bzip2 file patch diffutils \
      android-sdk-libsparse-utils e2fsprogs squashfs-tools bsdiff binutils-arm-linux-gnueabi \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
