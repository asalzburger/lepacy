# Minimal Ubuntu 24.04 + ROOT + DD4hep container for building and testing LEPacy.
#
# Builds only the headless DD4hep packages required by LEPacy (DDCore + DDRec +
# DDDetectors + UtilityApps), omitting Geant4/DDG4, EDM4hep, OpenGL/DDEve, etc.
# Automatically rebuilt and cached in GHCR by .github/workflows/dd4hep-tests.yml
# whenever this file changes (tagged by the sha256 of this Dockerfile).
FROM rootproject/root:6.34.00-ubuntu24.04

LABEL org.opencontainers.image.source="https://github.com/asalzburger/lepacy"
LABEL org.opencontainers.image.description="Minimal Ubuntu 24.04 + ROOT + DD4hep CI image for LEPacy"

WORKDIR /
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update -qq \
 && apt-get install -y --no-install-recommends \
      build-essential \
      cmake \
      ninja-build \
      git \
      ca-certificates \
      python3 \
      python3-pytest \
      libboost-dev \
      libsqlite3-dev \
      nlohmann-json3-dev \
      libxerces-c-dev \
 && rm -rf /var/lib/apt/lists/*

# Build minimal headless DD4hep:
#   - Mandatory (always built): GaudiPluginService, DDParsers, DDCore
#   - Optional packages required by LEPacy & its CTest smoke tests:
#       DDRec       (required by DDDetectors and UtilityApps)
#       DDDetectors (installs ${DD4hepINSTALL}/DDDetectors/compact/{elements,materials}.xml)
#       UtilityApps (provides geoPluginRun, materialScan, geoConverter)
ARG DD4HEP_VERSION=v01-39-01
RUN git clone --depth 1 --branch "${DD4HEP_VERSION}" https://github.com/AIDASoft/DD4hep.git /tmp/DD4hep \
 && bash -c 'set -euo pipefail && source /opt/root/bin/thisroot.sh && \
      cmake -S /tmp/DD4hep -B /tmp/DD4hep-build -G Ninja \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_STANDARD=17 \
        -DCMAKE_INSTALL_PREFIX=/opt/dd4hep \
        -DDD4HEP_BUILD_PACKAGES="DDRec DDDetectors UtilityApps" \
        -DDD4HEP_USE_XERCESC=ON \
        -DDD4HEP_USE_GEANT4=OFF \
        -DDD4HEP_USE_LCIO=OFF \
        -DDD4HEP_USE_EDM4HEP=OFF \
        -DDD4HEP_USE_HEPMC3=OFF \
        -DDD4HEP_USE_GEAR=OFF \
        -DDD4HEP_USE_TBB=OFF \
        -DDD4HEP_RELAX_PYVER=ON \
        -DDD4HEP_BUILD_EXAMPLES=OFF \
        -DBUILD_DOCS=OFF \
        -DBUILD_TESTING=OFF && \
      cmake --build /tmp/DD4hep-build -j"$(nproc)" && \
      cmake --install /tmp/DD4hep-build' \
 && echo /opt/dd4hep/lib > /etc/ld.so.conf.d/dd4hep.conf \
 && ldconfig \
 && rm -rf /tmp/DD4hep /tmp/DD4hep-build

ENV DD4hepINSTALL=/opt/dd4hep \
    DD4hep_DIR=/opt/dd4hep/cmake \
    CMAKE_PREFIX_PATH=/opt/dd4hep:/opt/root \
    PATH=/opt/dd4hep/bin:${PATH} \
    LD_LIBRARY_PATH=/opt/dd4hep/lib:/opt/root/lib \
    DD4HEP_LIBRARY_PATH=/opt/dd4hep/lib \
    ROOT_INCLUDE_PATH=/opt/dd4hep/include

CMD ["/bin/bash"]
