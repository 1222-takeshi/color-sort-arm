# Generates synthetic scenes in a test-owned directory, then runs the vision
# harness on them. Inputs: PYTHON, COLOR_SORT, TOOLS_DIR, SCENES_DIR.
foreach(var PYTHON COLOR_SORT TOOLS_DIR SCENES_DIR)
  if(NOT DEFINED ${var} OR "${${var}}" STREQUAL "")
    message(FATAL_ERROR "run_vision_harness.cmake: ${var} is required")
  endif()
endforeach()

# Refuse to delete anything that is not clearly a leftover scene directory.
if(NOT SCENES_DIR MATCHES "/vision_harness_scenes$")
  message(FATAL_ERROR "Unexpected scenes directory: ${SCENES_DIR}")
endif()
file(REMOVE_RECURSE "${SCENES_DIR}")
file(MAKE_DIRECTORY "${SCENES_DIR}")

set(ENV{PYTHONDONTWRITEBYTECODE} 1)
execute_process(COMMAND "${PYTHON}" "${TOOLS_DIR}/gen_scenes.py" "${SCENES_DIR}"
                RESULT_VARIABLE gen_status)
if(NOT gen_status EQUAL 0)
  message(FATAL_ERROR "gen_scenes.py failed (${gen_status})")
endif()
execute_process(COMMAND "${PYTHON}" "${TOOLS_DIR}/run_harness.py"
                        "${COLOR_SORT}" "${SCENES_DIR}"
                RESULT_VARIABLE run_status)
if(NOT run_status EQUAL 0)
  message(FATAL_ERROR "run_harness.py failed (${run_status}); "
                      "1 = clean criteria failed, 2 = run error")
endif()
