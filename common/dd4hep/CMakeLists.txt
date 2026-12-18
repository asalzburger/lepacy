cmake_minimum_required(VERSION 3.18)
project(LepacyDD4hep VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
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
  $<INSTALL_INTERFACE:include>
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
dd4hep_add_plugin(LepacyDD4hep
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

include(GNUInstallDirs)
install(TARGETS LepacyDD4hepCore LepacyDD4hep lepacy_dd4hep_check
  LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
  RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
