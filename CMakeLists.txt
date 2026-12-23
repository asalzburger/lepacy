cmake_minimum_required(VERSION 3.18)

project(LEPacy
  VERSION 0.1.0
  DESCRIPTION "Reviving the LEP detectors (ALEPH, DELPHI, L3, OPAL) in DD4hep"
  LANGUAGES CXX
)

# ---------------------------------------------------------------------------
# Global build defaults & options
# ---------------------------------------------------------------------------
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

option(LEPACY_BUILD_DD4HEP "Build shared C++ DD4hep SQLite builder plugin" ON)
option(LEPACY_BUILD_TESTING "Enable CTest unit and integration tests" ON)

# Unified build-tree layout (<build>/lib, <build>/bin) matching DD4hep / Key4hep
# Also ensures DD4hep's dd4hep_generate_rootmap WORKING_DIRECTORY is defined.
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_LIBDIR}")
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_LIBDIR}")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_BINDIR}")
set(LIBRARY_OUTPUT_PATH "${CMAKE_LIBRARY_OUTPUT_DIRECTORY}")

# Clean RPATH for both build tree and relocatable install tree
set(CMAKE_INSTALL_RPATH_USE_LINK_PATH TRUE)
if(APPLE)
  set(CMAKE_MACOSX_RPATH ON)
  set(CMAKE_INSTALL_RPATH "@loader_path;@loader_path/../${CMAKE_INSTALL_LIBDIR}")
else()
  set(CMAKE_INSTALL_RPATH "$ORIGIN:$ORIGIN/../${CMAKE_INSTALL_LIBDIR}")
endif()

# ---------------------------------------------------------------------------
# Subprojects (shared DD4hep plugin + any detector-specific C++ subprojects)
# ---------------------------------------------------------------------------
if(LEPACY_BUILD_DD4HEP)
  add_subdirectory(common/dd4hep)
endif()

foreach(_det IN ITEMS delphi aleph opal l3)
  if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/CMakeLists.txt")
    add_subdirectory("experiments/${_det}")
  endif()
endforeach()

# ---------------------------------------------------------------------------
# Install shared schema, Python packages/tools, display tools, and experiment assets
# ---------------------------------------------------------------------------
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/common/schema"
  DESTINATION "${CMAKE_INSTALL_DATADIR}/LEPacy/common"
)
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/common/display"
  DESTINATION "${CMAKE_INSTALL_DATADIR}/LEPacy/common"
  PATTERN "__pycache__" EXCLUDE
  PATTERN "*.pyc" EXCLUDE
)
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/common/python/"
  DESTINATION "${CMAKE_INSTALL_DATADIR}/LEPacy/python"
  PATTERN "__pycache__" EXCLUDE
  PATTERN "*.pyc" EXCLUDE
)

foreach(_det IN ITEMS delphi aleph opal l3)
  if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/compact")
    install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/compact"
      DESTINATION "${CMAKE_INSTALL_DATADIR}/LEPacy/experiments/${_det}"
    )
  endif()
  if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/display")
    install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/display"
      DESTINATION "${CMAKE_INSTALL_DATADIR}/LEPacy/experiments/${_det}"
    )
  endif()
  if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/tools")
    install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/tools"
      DESTINATION "${CMAKE_INSTALL_DATADIR}/LEPacy/experiments/${_det}"
      PATTERN "__pycache__" EXCLUDE
      PATTERN "*.pyc" EXCLUDE
    )
  endif()
endforeach()

# ---------------------------------------------------------------------------
# Runtime environment setup script: thislepacy.sh (build tree + install tree)
# ---------------------------------------------------------------------------
set(LEPACY_DD4HEP_ROOT "")
set(LEPACY_DD4HEP_LIBDIR "")
set(LEPACY_DD4HEP_INCDIR "")
if(LEPACY_BUILD_DD4HEP AND DEFINED DD4hep_DIR)
  get_filename_component(LEPACY_DD4HEP_ROOT "${DD4hep_DIR}/.." ABSOLUTE)
  if(EXISTS "${LEPACY_DD4HEP_ROOT}/lib")
    set(LEPACY_DD4HEP_LIBDIR "${LEPACY_DD4HEP_ROOT}/lib")
  elseif(EXISTS "${LEPACY_DD4HEP_ROOT}/lib64")
    set(LEPACY_DD4HEP_LIBDIR "${LEPACY_DD4HEP_ROOT}/lib64")
  endif()
  if(EXISTS "${LEPACY_DD4HEP_ROOT}/include")
    set(LEPACY_DD4HEP_INCDIR "${LEPACY_DD4HEP_ROOT}/include")
  endif()
endif()

# 1) Build-tree script (<build>/thislepacy.sh)
set(LEPACY_SETUP_IS_BUILD_TREE 1)
set(LEPACY_SETUP_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}")
set(LEPACY_SETUP_BUILD_DIR "${CMAKE_BINARY_DIR}")
set(LEPACY_SETUP_LIBDIR "${CMAKE_INSTALL_LIBDIR}")
set(LEPACY_SETUP_BINDIR "${CMAKE_INSTALL_BINDIR}")
set(LEPACY_SETUP_DATADIR "${CMAKE_INSTALL_DATADIR}")
configure_file(
  "${CMAKE_CURRENT_SOURCE_DIR}/cmake/thislepacy.sh.in"
  "${CMAKE_BINARY_DIR}/thislepacy.sh"
  @ONLY
)

# 2) Relocatable install-tree script (<prefix>/bin/thislepacy.sh)
set(LEPACY_SETUP_IS_BUILD_TREE 0)
configure_file(
  "${CMAKE_CURRENT_SOURCE_DIR}/cmake/thislepacy.sh.in"
  "${CMAKE_BINARY_DIR}/install_scripts/thislepacy.sh"
  @ONLY
)
install(PROGRAMS "${CMAKE_BINARY_DIR}/install_scripts/thislepacy.sh"
  DESTINATION "${CMAKE_INSTALL_BINDIR}"
)

# ---------------------------------------------------------------------------
# CMake package export (find_package(LEPacy))
# ---------------------------------------------------------------------------
configure_package_config_file(
  "${CMAKE_CURRENT_SOURCE_DIR}/cmake/LEPacyConfig.cmake.in"
  "${CMAKE_BINARY_DIR}/LEPacyConfig.cmake"
  INSTALL_DESTINATION "${CMAKE_INSTALL_LIBDIR}/cmake/LEPacy"
)
write_basic_package_version_file(
  "${CMAKE_BINARY_DIR}/LEPacyConfigVersion.cmake"
  VERSION "${PROJECT_VERSION}"
  COMPATIBILITY SameMajorVersion
)
install(FILES
  "${CMAKE_BINARY_DIR}/LEPacyConfig.cmake"
  "${CMAKE_BINARY_DIR}/LEPacyConfigVersion.cmake"
  DESTINATION "${CMAKE_INSTALL_LIBDIR}/cmake/LEPacy"
)
if(LEPACY_BUILD_DD4HEP)
  install(EXPORT LEPacyTargets
    NAMESPACE LEPacy::
    DESTINATION "${CMAKE_INSTALL_LIBDIR}/cmake/LEPacy"
  )
endif()

# ---------------------------------------------------------------------------
# CTest integration (Python unit suites + end-to-end DD4hep smoke test)
# ---------------------------------------------------------------------------
if(LEPACY_BUILD_TESTING)
  include(CTest)
  find_package(Python3 COMPONENTS Interpreter REQUIRED)

  add_test(
    NAME lepacy_python_common
    COMMAND "${Python3_EXECUTABLE}" -m unittest discover -s "${CMAKE_CURRENT_SOURCE_DIR}/common/tests" -v
  )
  set_tests_properties(lepacy_python_common PROPERTIES
    ENVIRONMENT "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/common/python"
  )

  foreach(_det IN ITEMS delphi aleph opal l3)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/tests")
      add_test(
        NAME "lepacy_python_${_det}"
        COMMAND "${Python3_EXECUTABLE}" -m unittest discover -s "${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/tests" -v
      )
      set_tests_properties("lepacy_python_${_det}" PROPERTIES
        ENVIRONMENT "PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}/common/python:${CMAKE_CURRENT_SOURCE_DIR}/experiments/${_det}/tools"
      )
    endif()
  endforeach()

  if(LEPACY_BUILD_DD4HEP)
    add_test(
      NAME lepacy_dd4hep_mini_e2e
      COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/cmake/run_dd4hep_smoke.py"
              --source-dir "${CMAKE_CURRENT_SOURCE_DIR}"
              --build-dir "${CMAKE_BINARY_DIR}"
              --check-bin "$<TARGET_FILE:lepacy_dd4hep_check>"
    )
    add_test(
      NAME lepacy_dd4hep_aleph_e2e
      COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/cmake/run_aleph_dd4hep_smoke.py"
              --source-dir "${CMAKE_CURRENT_SOURCE_DIR}"
              --build-dir "${CMAKE_BINARY_DIR}"
              --check-bin "$<TARGET_FILE:lepacy_dd4hep_check>"
    )
    add_test(
      NAME lepacy_dd4hep_opal_e2e
      COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/cmake/run_opal_dd4hep_smoke.py"
              --source-dir "${CMAKE_CURRENT_SOURCE_DIR}"
              --build-dir "${CMAKE_BINARY_DIR}"
              --check-bin "$<TARGET_FILE:lepacy_dd4hep_check>"
    )
    add_test(
      NAME lepacy_dd4hep_l3_e2e
      COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/cmake/run_l3_dd4hep_smoke.py"
              --source-dir "${CMAKE_CURRENT_SOURCE_DIR}"
              --build-dir "${CMAKE_BINARY_DIR}"
              --check-bin "$<TARGET_FILE:lepacy_dd4hep_check>"
    )
  endif()
endif()
