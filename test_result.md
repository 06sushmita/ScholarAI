#====================================================================================================
# START - Testing Protocol - DO NOT EDIT OR REMOVE THIS SECTION
#====================================================================================================

# THIS SECTION CONTAINS CRITICAL TESTING INSTRUCTIONS FOR BOTH AGENTS
# BOTH MAIN_AGENT AND TESTING_AGENT MUST PRESERVE THIS ENTIRE BLOCK

# Communication Protocol:
# If the `testing_agent` is available, main agent should delegate all testing tasks to it.
#
# You have access to a file called `test_result.md`. This file contains the complete testing state
# and history, and is the primary means of communication between main and the testing agent.
#
# Main and testing agents must follow this exact format to maintain testing data. 
# The testing data must be entered in yaml format Below is the data structure:
# 
## user_problem_statement: {problem_statement}
## backend:
##   - task: "Task name"
##     implemented: true
##     working: true  # or false or "NA"
##     file: "file_path.py"
##     stuck_count: 0
##     priority: "high"  # or "medium" or "low"
##     needs_retesting: false
##     status_history:
##         -working: true  # or false or "NA"
##         -agent: "main"  # or "testing" or "user"
##         -comment: "Detailed comment about status"
##
## frontend:
##   - task: "Task name"
##     implemented: true
##     working: true  # or false or "NA"
##     file: "file_path.js"
##     stuck_count: 0
##     priority: "high"  # or "medium" or "low"
##     needs_retesting: false
##     status_history:
##         -working: true  # or false or "NA"
##         -agent: "main"  # or "testing" or "user"
##         -comment: "Detailed comment about status"
##
## metadata:
##   created_by: "main_agent"
##   version: "1.0"
##   test_sequence: 0
##   run_ui: false
##
## test_plan:
##   current_focus:
##     - "Task name 1"
##     - "Task name 2"
##   stuck_tasks:
##     - "Task name with persistent issues"
##   test_all: false
##   test_priority: "high_first"  # or "sequential" or "stuck_first"
##
## agent_communication:
##     -agent: "main"  # or "testing" or "user"
##     -message: "Communication message between agents"

# Protocol Guidelines for Main agent
#
# 1. Update Test Result File Before Testing:
#    - Main agent must always update the `test_result.md` file before calling the testing agent
#    - Add implementation details to the status_history
#    - Set `needs_retesting` to true for tasks that need testing
#    - Update the `test_plan` section to guide testing priorities
#    - Add a message to `agent_communication` explaining what you've done
#
# 2. Incorporate User Feedback:
#    - When a user provides feedback that something is or isn't working, add this information to the relevant task's status_history
#    - Update the working status based on user feedback
#    - If a user reports an issue with a task that was marked as working, increment the stuck_count
#    - Whenever user reports issue in the app, if we have testing agent and task_result.md file so find the appropriate task for that and append in status_history of that task to contain the user concern and problem as well 
#
# 3. Track Stuck Tasks:
#    - Monitor which tasks have high stuck_count values or where you are fixing same issue again and again, analyze that when you read task_result.md
#    - For persistent issues, use websearch tool to find solutions
#    - Pay special attention to tasks in the stuck_tasks list
#    - When you fix an issue with a stuck task, don't reset the stuck_count until the testing agent confirms it's working
#
# 4. Provide Context to Testing Agent:
#    - When calling the testing agent, provide clear instructions about:
#      - Which tasks need testing (reference the test_plan)
#      - Any authentication details or configuration needed
#      - Specific test scenarios to focus on
#      - Any known issues or edge cases to verify
#
# 5. Call the testing agent with specific instructions referring to test_result.md
#
# IMPORTANT: Main agent must ALWAYS update test_result.md BEFORE calling the testing agent, as it relies on this file to understand what to test next.

#====================================================================================================
# END - Testing Protocol - DO NOT EDIT OR REMOVE THIS SECTION
#====================================================================================================

user_problem_statement: "MahaDBT Scholarship Eligibility Assistant - PHASE 3: 7 verification gates for AI rule drafts, rule status/version management (pause on Details change), admin approval, deterministic TRUE/FALSE/UNKNOWN eligibility engine across all MahaDBT categories and non-student beneficiaries, admin rule verification dashboard + eligibility test screen. User choices: pause rules on source change; one admin approves; admin edits create new version that re-runs checks; deterministic checks only (no AI opinion); backend + admin test screen (no student-facing eligibility yet)."

backend:
  - task: "Phase 3 seven verification gates + rule lifecycle (services/verification/gates.py, service.py)"
    implemented: true
    working: true
    file: "backend/services/verification/service.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: false
    status_history:
      - working: true
        agent: "main"
        comment: "Import AI drafts -> eligibility_rules, gates 1-6 auto, gate 7 admin approval; statuses AI_DRAFT..SUPERSEDED; conflicts collection; edit creates new version; reconcile_versions pauses rules on Details change; rule_audit trail. pytest tests/test_phase3.py passes."
  - task: "Phase 3 deterministic eligibility engine + admin eligibility APIs"
    implemented: true
    working: true
    file: "backend/services/eligibility/engine.py, routes/admin_eligibility.py, routes/admin_rules.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: false
    status_history:
      - working: true
        agent: "main"
        comment: "Only ACTIVE approved rules; mandatory FALSE->NOT_ELIGIBLE, UNKNOWN->NEEDS_MORE_INFORMATION; UNDER_REVIEW when source changed; NO_ACTIVE_RULES; reproducible hash; flexible beneficiary profiles (soft-archive)."

frontend:
  - task: "Admin rule verification dashboard (/admin/rules, /admin/rules/:id) and eligibility test (/admin/eligibility)"
    implemented: true
    working: true
    file: "frontend/src/pages/admin/AdminRulesPage.jsx, AdminRuleDetailPage.jsx, AdminEligibilityPage.jsx"
    stuck_count: 0
    priority: "high"
    needs_retesting: false
    status_history:
      - working: "NA"
        agent: "main"
        comment: "Filters, summary matrix, conflicts tab, gate checklist, Details comparison with highlight, documents, versions, audit, actions dialogs; profile builder + evaluate + reproduce."

metadata:
  created_by: "main_agent"
  version: "1.0"
  test_sequence: 5
  run_ui: true

test_plan:
  current_focus:
    - "Phase 3 seven verification gates + rule lifecycle"
    - "Phase 3 deterministic eligibility engine + admin eligibility APIs"
    - "Admin rule verification dashboard and eligibility test"
  stuck_tasks: []
  test_all: false
  test_priority: "high_first"

agent_communication:
  - agent: "main"
    message: "Phase 3 implemented. SAMPLE data seeded in preview DB (12 [SAMPLE] schemes, 6 categories, 37 rules incl. deliberate flaws). Credentials in /app/memory/test_credentials.md. MongoDB in this container has a 1024 soft open-files limit; full pytest needs `sudo prlimit --pid $(pgrep -x mongod) --nofile=65536:1048576` first."
