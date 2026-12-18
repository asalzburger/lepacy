cmake_minimum_required(VERSION 3.18)
project(LepacyDD4hep VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

include(GNUInstallDirs)
if(NOT DEFINED LIBRARY_OUTPUT_PATH OR "${LIBRARY_OUTPUT_PATH}" STREQUAL "")
  set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_LIBDIR}")
  set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_LIBDIR}")
  set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_BINDIR}")
  set(LIBRARY_OUTPUT_PATH "${CMAKE_LIBRARY_OUTPUT_DIRECTORY}")
endif()

find_package(DD4hep REQUIRED COMPONENTS DDCore)
find_package(SQLite3 REQUIRED)
find_package(nlohmann_json REQUIRED)

# Core library: SQLite reader + deduplicating DD4hep geometry/field builder
add_library(LepacyDD4hepCore SHARED
  src/LepacyDBReader.cpp
  src/LepacyGeometryBuilder.cpp
)
target_include_directories(LepacyDD4hepCore PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>
)
if(TARGET SQLite3::SQLite3)
  set(LEPACY_SQLITE_TARGET SQLite3::SQLite3)
else()
  set(LEPACY_SQLITE_TARGET SQLite::SQLite3)
endif()

target_link_libraries(LepacyDD4hepCore PUBLIC
  DD4hep::DDCore
  ${LEPACY_SQLITE_TARGET}
  nlohmann_json::nlohmann_json
)
target_compile_options(LepacyDD4hepCore PRIVATE -Wall -Wextra -Wpedantic)

# DD4hep compact XML plugin: DECLARE_DETELEMENT(LepacySQLiteDetector, ...)
# Pass NOINSTALL so we install once below (with EXPORT when built from LEPacy root);
# dd4hep_generate_rootmap still installs libLepacyDD4hep.components automatically.
dd4hep_add_plugin(LepacyDD4hep
  NOINSTALL
  SOURCES src/LepacySQLiteDetector.cpp
  USES LepacyDD4hepCore DD4hep::DDCore
)
target_compile_options(LepacyDD4hep PRIVATE -Wall -Wextra -Wpedantic)

# Standalone verification & benchmark executable
add_executable(lepacy_dd4hep_check tests/lepacy_dd4hep_check.cpp)
target_link_libraries(lepacy_dd4hep_check PRIVATE
  LepacyDD4hepCore
  DD4hep::DDCore
)
target_compile_options(lepacy_dd4hep_check PRIVATE -Wall -Wextra -Wpedantic)

if(CMAKE_SOURCE_DIR STREQUAL PROJECT_SOURCE_DIR)
  install(TARGETS LepacyDD4hepCore LepacyDD4hep lepacy_dd4hep_check
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
  )
else()
  install(TARGETS LepacyDD4hepCore LepacyDD4hep lepacy_dd4hep_check
    EXPORT LEPacyTargets
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
  )
endif()
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
