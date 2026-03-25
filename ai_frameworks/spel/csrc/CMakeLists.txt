set(LIBRARY_NAME torch_spel)

file(GLOB_RECURSE SOURCE_FILES
    "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp"
)
list(APPEND SOURCE_FILES "${SPEL_GEN_FILE}")
set_source_files_properties("${SPEL_GEN_FILE}" PROPERTIES GENERATED TRUE)

if(WITH_COVERAGE)
    add_compile_options(-O0 -g --coverage)
    add_link_options(--coverage)
endif()

add_library(${LIBRARY_NAME} SHARED ${SOURCE_FILES})

# Link torch_cpu and backend shared libraries
# Use --no-as-needed to ensure backend libraries are kept even if symbols are only used at runtime
target_link_libraries(${LIBRARY_NAME} PRIVATE torch_cpu_library)

foreach(_backend IN LISTS BACKEND_NAMES)
    target_link_libraries(${LIBRARY_NAME} PRIVATE -Wl,--no-as-needed ${_backend} -Wl,--as-needed)
endforeach()

# Include directories
target_include_directories(${LIBRARY_NAME} PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}
)

install(TARGETS ${LIBRARY_NAME}
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_LIBDIR}
)
