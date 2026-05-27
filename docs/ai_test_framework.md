# AI Assistant and Reference Extraction Test Framework

This document defines the test framework for the `AI assistant` and the downstream `Reference Extraction` module in `quasar-main`.

The framework is designed for the current project constraints:

- Only one computer is available for development and testing.
- The main risks are production issues after reverse proxying.
- Testing currently focuses on `AI assistant` and `Reference Extraction`.
- The first stage emphasizes production validation, repeatable execution, and traceable evidence.

The goal is to build a lightweight but complete testing framework that can support:

- local debugging
- production smoke testing
- repeated execution
- duration statistics
- failure evidence collection
- future integration with commercial test platforms

## Test Scope

### AI assistant

Test focus:

- page accessibility
- question submission
- answer rendering
- structured response rendering
- visible error feedback
- production API routing after reverse proxy
- repeated question execution driven by a question table

### Reference Extraction

Test focus:

- page accessibility
- file upload
- processing state
- extraction result rendering
- visible error feedback
- reverse proxy upload path validation
- stage-by-stage duration measurement

## Timing Design for Reference Extraction

Measure the flow by stage:

1. `upload_start -> upload_end`
2. `upload_end -> processing_visible`
3. `processing_visible -> result_visible`
4. `result_visible -> render_complete`
5. `page_start -> render_complete`

For reporting, write:

- `upload_duration_ms`
- `processing_wait_duration_ms`
- `result_render_duration_ms`
- `total_duration_ms`

If a failure happens, record which stage failed.

