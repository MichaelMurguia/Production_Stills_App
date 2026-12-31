# Test Matrix

**Generated** — `python -m scripts.test_matrix`. Do not hand-edit: a test
asserts this file is exactly what the generator produces, so an edit here
fails the suite instead of silently drifting. The prose that a generator
cannot derive lives in the script's own PREAMBLE and NOTES.

Two suites, both green before any push (CLAUDE.md):

| suite | command |
|---|---|
| Product app | `python -m unittest discover -s tests` |
| Storefront | `cd storefront && python -m unittest discover -s tests` |

Counts are test methods parsed from source, inherited ones included. They
land within a few of a live run — close enough to see the shape of the
suite, and stable enough that this file can assert against itself.

The standing convention: **every feature or bug fix updates or extends the
tests for what it touched, in the same commit**, and a bug that reached the
user gets a regression test carrying that user's real data — the reporting
production's own hexes, the reporting screenplay's own filenames — before
the fix. Tests never touch a real install: `app.paths` is redirected to a
temp home and external services are faked.


**2678 tests** across 190 files.


## Product app — 2383 tests in 167 files

| File | Tests | What it holds |
|---|---:|---|
| `test_a_pass_does_not_outlive_its_key.py` | 7 | A stored test result must not outlive the credential it tested. |
| `test_a_read_names_the_draft_it_read.py` | 9 | A read names the draft it read, and a stage does not retract itself. |
| `test_a_subject_has_a_profile_and_two_doors.py` | 23 | A subject carries a profile, and two ways to get a picture. |
| `test_add_panel.py` | 5 | Add a panel from the panels workbench (user 2026-08-09). |
| `test_all_imagery_is_generated_and_changeable.py` | 15 | The world build generates all imagery, right, and all of it can be changed. |
| `test_anchor_consolidation.py` | 63 | One question per anchor (user 2026-08-16: "we now have duplicative entries and we should consolidate"). |
| `test_anchors_stay_in_step.py` | 32 | Regression, user-hit 2026-08-22 and reproduced from the install. |
| `test_app_api.py` | 24 | Functional pass over the app's API surface via TestClient: the cloud auth gate, the projects lifecycle, and healthz — all against a throwaway home so  |
| `test_approval_snapshot.py` | 26 | One breakdown, per-panel gates — the foundation (user rulings 2026-08-16). |
| `test_audit_fixes.py` | 14 | Regression tests for the 2026-08-02 product-app audit batch: path traversal guards, canvas bounds, corrupt-state resilience, model-JSON shape, quarant |
| `test_autofill_board_type.py` | 20 | The board's shape is the user's decision (user-hit 2026-08-07). |
| `test_backup_import.py` | 30 | Importing a backup INTO an existing production (2026-08-06). |
| `test_backup_security.py` | 7 | Backup roundtrip + security invariants: no keys in backups, zip-slip refused, restore never overwrites, traversal ids 404, headers present, and the re |
| `test_bible.py` | 5 | Bible section model: every non-system ## section is a design language, environments ride the level-3 container, and render_context injects in the docu |
| `test_bible_editor.py` | 1 | The Art Direction Bible panel: one button, at the top, four verbs. |
| `test_bible_reader.py` | 5 | The Bible is written as markdown and read as a document. |
| `test_bible_selection.py` | 19 | R1 — selection, not truncation. |
| `test_bible_self_check.py` | 16 | R2 — does the Art Direction Bible agree with itself? |
| `test_board_layout.py` | 5 | The board's layout is worked out twice: app/sheet.py draws the file and app/static/boards.js answers a drag. |
| `test_boards.py` | 38 | Stage 05: a board is always the scene's approved pictures as they are now, arranged how the user left them, and an export is a file of exactly that. |
| `test_breakdown_lifecycle.py` | 14 | A breakdown from its first save to its deletion: nothing is lost, nothing is left for the next one, and no order of steps ends where the user cannot g |
| `test_breakdown_page.py` | 29 | One open breakdown: what each save sends, and what is refused. |
| `test_brief_amend.py` | 5 | The panel brief is editable BETWEEN takes (user 2026-08-08). |
| `test_camera.py` | 26 | Camera & composition language (user 2026-08-09). |
| `test_camera_recipes.py` | 14 | A1 — the camera recipes, read as a fourth style library. |
| `test_canon_2026_08_07.py` | 6 | NON_CANON_REVIEW_2026-08-07 — the seven rulings, held. |
| `test_cast_is_a_row_and_a_screen.py` | 4 | Step 03 is a row on the stage, and the cast is a screen. |
| `test_cast_screen.py` | 4 | The cast screen — a roster, and a detail that is a screen. |
| `test_casting_urls_and_plates.py` | 21 | Five reports from one session (user, 2026-10-17). |
| `test_cinematography_grammar.py` | 37 | The cinematography grammar that rides a render — and the ability to take it back (user 2026-08-16: "the doc provides a prompt — shouldn't we apply the |
| `test_citation_is_verified.py` | 16 | No route may file SCRIPT_EXPLICIT for a line the screenplay does not contain. |
| `test_composition.py` | 13 | Scene composition check (2026-08-13). |
| `test_concurrent_generation.py` | 1 | Two panels rendered simultaneously must be two separate prompts. |
| `test_connectors.py` | 19 | Connector registry, state derivation, filters, enable rules (N1) — all against a temp install home; no network anywhere in this file. |
| `test_consolidate_revisions.py` | 32 | Collapsing a revision chain into one breakdown (user ruling 2026-08-16, "Yes Collapse", asked for concretely 2026-08-16: "I still have 2 CANYON_GRM br |
| `test_correction_intake.py` | 21 | Correction intake (2026-08-13): a rejection becomes structure. |
| `test_credential_blocker.py` | 38 | A missing credential is a blocker (user ruling 2026-08-18). |
| `test_credentials_stay_put.py` | 19 | A pasted API key must not leave the machine it was pasted on. |
| `test_debug_tools.py` | 8 | Debug tools (user request 2026-08-03): the mock engine — the whole pipeline scan → bible → breakdown → panels → board on static content, zero model ca |
| `test_deep_links.py` | 9 | Every stage and selection is a shareable URL (user 2026-08-12): /panels/SPEC-0001, /boards/SPEC-0001/BOARD-0002, /boards/SPEC-0001/arrange. |
| `test_dependencies_are_pinned.py` | 2 | A studio installs the packages the suite passed with, never whatever was released that morning. |
| `test_design_language_thumbnails.py` | 14 | Every design-language card gets a thumbnail — rendered by the pipeline. |
| `test_design_page.py` | 27 | The Production Design page: what is left to do is one rule everywhere, a user's words reach the read and the Art Bible together, and nothing on the pa |
| `test_design_tokens.py` | 50 | Mechanical token assertions (design-verify step 4, standing suite). |
| `test_docs_are_current.py` | 4 | Documentation that can go stale is derived, not restated. |
| `test_engine_sends_plates.py` | 8 | Which engines put the reference IMAGES in front of the image model. |
| `test_every_route_is_reachable.py` | 6 | Every route a user needs must be reachable from the UI. |
| `test_file_pickers.py` | 2 | Programmatic file pickers must be attached to the document. |
| `test_first_pass_is_the_pipeline.py` | 10 | The first pass is the product's pipeline, under the real Bible. |
| `test_first_user_test_stop1.py` | 13 | Stop 1 of the first-user-test plan: nothing is lost, nothing refuses silently. |
| `test_first_user_test_stop2.py` | 36 | Stop 2: the panel renders what the panel says. |
| `test_first_user_test_stop4.py` | 5 | Stop 4: the app fills it in, and says so. |
| `test_framing_selection.py` | 17 | A3 — the pass that read the scene names the shot. |
| `test_generate_units.py` | 5 | Engine-facing unit rules: size legality (×16, ≤3840, no upscaling), the ChatGPT-pipeline preset clamp, and deterministic keyword derivation. |
| `test_harness_tooling.py` | 17 | HARNESS tooling (2026-08-13): the fixture recorder and the replay harness builder. |
| `test_help.py` | 24 | Settings, Workflow and FAQ, and the fixes that came with them (2026-12-31): lines a new draft lost stay listed until the user settles them, a closed p |
| `test_image_variants.py` | 21 | Display-tier image serving (app.imaging + candidate/reference resolvers). |
| `test_isolation_guard.py` | 2 | Every test file isolates itself before it can import the app. |
| `test_loc_cap.py` | 6 | A long list shows its head and states its tail (SCAN_CONSOLIDATION §3). |
| `test_location_acts.py` | 14 | The location list reads in acts, chronologically (user 2026-08-16: "LOCATION list should be divided into 3 acts if they can be derived from the screen |
| `test_locations.py` | 38 | The places a production is set in: Production Design owns the place, a breakdown owns what happens there. |
| `test_locations_screen.py` | 8 | Locations in a breakdown, on a panel and in Take settings. |
| `test_lock_is_not_freeze.py` | 5 | A LOCK is not a FREEZE. |
| `test_look_tests.py` | 23 | Try the look: one cast member or one location, never both, one picture for each model chosen, and nothing paid for twice. |
| `test_medium_guard.py` | 4 | Regression (user-hit 2026-08-06): a bake-off sample rendered photo-real past an attached BOARD_RENDERING_STYLE anchor. |
| `test_models_page.py` | 19 | Settings, Models (2026-12-30). |
| `test_name_acts.py` | 10 | Naming the acts is its own small call (user 2026-08-16: "No Act Titles", reported on an analysis that predates the field). |
| `test_narrative.py` | 12 | F6 backend (narrative via OpenRouter/Claude): the narrative role runs on the stored Anthropic key or the OpenRouter connection — dispatch, gating, set |
| `test_narrative_calls_use_the_studios_engine.py` | 3 | Every narrative call with no provider named uses the studio's engine. |
| `test_no_control_bytes.py` | 2 | No control bytes in source. |
| `test_no_on_page_explanations.py` | 9 | RULED (user) 2026-10-07: no on-page explanations or instructions. |
| `test_no_scroll_jump.py` | 1 | Redrawing the panels host must not throw the reader to the top (user 2026-08-16: "when I click on the frames in the strip the page jumps to the top. |
| `test_not_a_valid_key.py` | 10 | A key the provider does not recognise reads "That is not a valid key." User-hit 2026-10-04, in the connect-a-key modal: the previous error |
| `test_object_ref_detach.py` | 14 | A required object can be ruled NOT covered by a reference group (user 2026-08-16: "I have reference for 'airlock hatch behind Sal' and its green but t |
| `test_object_ref_matching.py` | 9 | One rule for "does this phrase name that thing", shared by every surface that asks (user-caught 2026-08-16: a panel with the required object "Sal's ey |
| `test_one_resolved_manifest.py` | 5 | One fact, one computation — the manifest, the count, and the arrange room's SHORT verdict. |
| `test_openai_models.py` | 18 | One OpenAI key offers every image model OpenAI lists for it (rule 32). |
| `test_opening_a_breakdown_is_quick.py` | 5 | Opening one breakdown read the same three style documents about 900 times, and the Screenplay page opened every breakdown to add up one number (found  |
| `test_p1_lifecycle.py` | 9 | P1 coverage from docs/TEST_MATRIX.md: the sheet lock/hash contract, the candidate lifecycle, and the assemble endpoint — the behaviors that guard cano |
| `test_palette_distinctness.py` | 17 | Four design languages must not share one palette. |
| `test_palette_order.py` | 10 | Band order in a palette ramp (PALETTE_GROUPS_PLAN §1, §5). |
| `test_panel_camera.py` | 14 | Classical Adventure asked for 28–35mm while the panel said 18mm, and the prompt sent both (user, 2026-12-28). |
| `test_panel_details.py` | 8 | Panel details, as redesigned 2026-12-28: one list of what the panel must include, each object with what it rests on. |
| `test_panel_framing.py` | 21 | A2 — the framing a panel renders at, chosen before the spend. |
| `test_panels_page.py` | 19 | The Panels page (built 2026-12-28 from the design bundle; rule 28). |
| `test_panels_page_server.py` | 7 | What the Panels page asks the server for since 2026-12-28: a count that answers when there are too many, a crop that says what to copy, and failures t |
| `test_panels_screen.py` | 54 | The Panels page, as redesigned 2026-12-28 (rule 28, rule 29, rule 33): what each state offers, what a new take is sent, and what is never done without |
| `test_panels_send_what_they_say.py` | 29 | What Panels shows, what is sent, what is paid for and what is kept agree (review of 2026-12-29). |
| `test_paths_projects.py` | 5 | Multi-project home: switching repoints every mutable path, the legacy root layout is always project '', and the active pointer persists. |
| `test_period_survives.py` | 11 | The period a director states must survive a re-scan. |
| `test_pipeline.py` | 5 | The scripts layer end to end: validate, compile, audit. |
| `test_popups.py` | 13 | The shared pop-ups (rule 48): questions, messages, the color windows and the bar that shows when the app stops answering. |
| `test_prepare_and_render.py` | 13 | Scene Breakdowns and Panels as two sides of one panel (rule 31): the bar they share, the way from one to the other, and what a draft is offered. |
| `test_product_rules_ship.py` | 5 | The product's rules ship with the product. |
| `test_production_design_keeps.py` | 20 | What the user did in Production Design survives a save, a re-read, a re-run and a merge, and the right picture is the one that is sent. |
| `test_production_design_r4.py` | 7 | Production Design, round 4: an Overview with primary tabs and item pages. |
| `test_production_design_ui.py` | 9 | PRODUCTION_DESIGN_UI_PLAN_2026-08-28 — the standing contracts. |
| `test_productions_page.py` | 24 | Settings, Productions (2026-12-30): what a backup costs and when it counts, putting a replaced production back, clearing storage, covers and names, an |
| `test_prompt_composition.py` | 7 | R1.5 — what a compiled prompt is actually made of. |
| `test_prompt_download.py` | 1 | The compiled-prompt download (user 2026-08-06). |
| `test_prompt_edit.py` | 2 | Step 05's verb says "Read & edit" and both halves have to be true (user-caught 2026-08-16: "there is a 'Read and Edit' button on the prompt, but I can |
| `test_prompt_limit.py` | 10 | C9: a prompt an engine cannot take is refused before the spend. |
| `test_read_first.py` | 11 | What the code review of 2026-12-31 found: a build from an earlier draft, a read nobody else could see, and work that ended without anyone being told. |
| `test_reference_page.py` | 17 | The Reference page (2026-12-30): one thing is all its pictures, what shots match is one setting for them, and what the page says is what a take gets. |
| `test_reference_roles.py` | 6 | Reference role jurisdiction — what each role tells the model it controls. |
| `test_rejection_notes.py` | 9 | Rejection notes survive their takes (user ruling 2026-08-13). |
| `test_render_resilience.py` | 2 | A cut connection must not read as a failed render (user 2026-08-09). |
| `test_replace_a_take.py` | 9 | A take's picture replaced by the user's own (2026-12-28, rule 20): the take keeps its place, the picture it had is kept, and swapping loses neither. |
| `test_required_object_refs.py` | 10 | A required object names a subject the way the SCRIPT does (user-caught 2026-08-16: "the script specifically mentions Sal — why would the required obje |
| `test_rescan_and_questions.py` | 34 | Rescanning swatches, answered design questions, and the hour that wasn't. |
| `test_revision_scope_ui.py` | 2 | One board across revisions — client wiring pins (2026-08-13). |
| `test_revisions_are_inert.py` | 7 | After consolidation the revision machinery answers nothing. |
| `test_revisions_board.py` | 29 | One board per creative unit (user model, 2026-08-13). |
| `test_role_head_legacy.py` | 9 | A titled reference still belongs to its family (user 2026-08-07). |
| `test_saved_panel_prompt.py` | 9 | A hand-edited prompt can be SAVED onto the panel (user 2026-08-16: "I need to be able to Save the prompt once I edit it — explicit button"). |
| `test_saved_prompt_follows_art_direction.py` | 12 | Regression, user-hit 2026-08-22 and reproduced end to end. |
| `test_saved_work_is_protected.py` | 26 | Saved work is never quietly replaced (app/PRODUCT_RULES.md, rule 21). |
| `test_sb_styles.py` | 7 | sb.css: the styles of the redrawn screens (2026-12-27). |
| `test_scan_screenplay.py` | 25 | Tell the app anything about a panel; it re-reads the screenplay. |
| `test_scene_anchor.py` | 14 | Scene anchor regression (user-hit 2026-08-06): a breakdown run for "INT_BRIEFING_ROOM_DAY_V01" drafted the crash site. |
| `test_scene_images.py` | 22 | The scene card's picture: when it is made, what it is made from, and what can never happen to it (rule 24, rule 25). |
| `test_scene_library.py` | 12 | Panel details offered the whole library: a character from another film half and a base the scene never visits (user, 2026-12-28). |
| `test_scenes.py` | 14 | The script by page and scene, and the scenes a breakdown covers. |
| `test_screenplay_formats.py` | 9 | The five formats the app claims, actually read. |
| `test_screenplay_two_copies.py` | 6 | Two copies of the screenplay, and only one of them costs money (user rule, 2026-08-16). |
| `test_script_page.py` | 9 | The Scene Breakdowns page: the script on top, one thing below it. |
| `test_secrets_at_rest.py` | 30 | Credentials are wrapped on disk, and the app never lies about whether. |
| `test_stage_one_needs_no_engine.py` | 22 | Uploading a screenplay costs nothing, so it does not wait for a key. |
| `test_stamp_reports_what_was_sent.py` | 8 | A take's framing badge must describe the text that was SENT. |
| `test_step_numbers.py` | 3 | Copy that names a wizard step names the right one. |
| `test_step_sequence.py` | 25 | The step sequence — STEP_SEQUENCE_SPEC_2026-08-14, mock hier-4a. |
| `test_step_sequence_03.py` | 4 | Stage 03 in the step vocabulary — STEP_SEQUENCE_SPEC Part 3, mock hier-5a. |
| `test_storage_guard.py` | 9 | Disk space is a gate, not a 502 (user 2026-08-07). |
| `test_story_anchor_examples.py` | 17 | Style anchor examples drawn from the story. |
| `test_story_references.py` | 13 | References: supporting documents beside the screenplay. |
| `test_style_anchors.py` | 12 | The four-anchor ruling (2026-08-03): three movie parameters + one board parameter auto-attach, capped per role; board layout is assembly grammar. |
| `test_style_hedges.py` | 12 | C3 — a style's own hedges, reported to the author who wrote them. |
| `test_style_libraries.py` | 37 | Three anchors, three documents, one parser. |
| `test_style_plate_tooling.py` | 11 | The two scripts that stand between a folder of renders and the picker. |
| `test_stylesheet_parses.py` | 4 | The stylesheet must actually parse. |
| `test_subject_identity_match.py` | 16 | The SUBJECT IDENTITIES block missed the same way the workbench did. |
| `test_suggested_anchors.py` | 17 | The screenplay proposes the look, and colour leaves step 01. |
| `test_suite_hygiene.py` | 3 | The suite checks itself for dead tests. |
| `test_swatch_edit.py` | 31 | Swatch labels, hero colours and recolour (user 2026-08-06). |
| `test_swatches.py` | 13 | Color swatches (NON-CANON widget, user-directed 2026-08-05): the swatch reference endpoint renders pure solid pixels with the facts in the notes; prop |
| `test_tabs_never_lock.py` | 5 | Tabs never lock; an empty one is only empty (rule 22). |
| `test_text_overrides_publish.py` | 17 | An admin's text edit reaches every studio at the next redeploy. |
| `test_the_anchor_row_shows_what_was_chosen.py` | 18 | The anchor cards wear the look they were set to. |
| `test_the_character_screen_asks_for_a_verdict.py` | 17 | A character's own screen, and the verdict it asks for. |
| `test_the_findings_read_in_order.py` | 2 | The findings show what the read found, not just how much of it. |
| `test_the_pdf_never_reaches_a_model.py` | 12 | The raw upload is for the user to read. |
| `test_the_read.py` | 17 | The Screenplay page: the read, the approvals, and what each says. |
| `test_the_release_review_findings.py` | 19 | Eight defects found reviewing the 2026.08.05.90 batch, and their fixes. |
| `test_time_and_place.py` | 10 | Time and Place are stated before anything is rendered. |
| `test_token_economy.py` | 12 | What a model call costs, and what happens when it runs out. |
| `test_tone_type_and_rerun.py` | 11 | Tone and Type choose the board rendering style; Production Design re-runs. |
| `test_tutorial_does_not_poll.py` | 9 | An idle tab must not talk to the server. |
| `test_tutorials.py` | 42 | The tutorial system: content, vocabulary, and the two places it can rot. |
| `test_vocabulary.py` | 2 | One act, one name. |
| `test_what_the_take_rendered_from.py` | 1 | C4 — a take can say what it was actually rendered from. |
| `test_withdraw_approval_ui.py` | 5 | An approved panel can go back to draft WITHOUT being rejected (user 2026-08-16: "I need to be able to put an approved panel back into draft without ha |
| `test_wizard_merge.py` | 5 | Re-run merge semantics (Gap 5 rulings): confirmed work survives by name, fresh finds arrive PROPOSED, answered questions are never touched. |
| `test_words.py` | 4 | This is a tool (user, 2026-12-30). |
| `test_work_stays_in_its_production.py` | 7 | A request or a build stays in the production it started in. |
| `test_world_build.py` | 26 | Process World Visualization: Production Design fills itself in. |
| `test_world_fidelity.py` | 34 | The Beltminers re-run, 2026-10-21 — product rules 16 to 20. |
| `test_worlds.py` | 13 | A world is a design language and its environments, linked and never merged. |


## Storefront — 295 tests in 23 files

| File | Tests | What it holds |
|---|---:|---|
| `test_account_keeps_its_promise.py` | 8 | Regression, user-hit 2026-08-22 on the live site. |
| `test_account_page.py` | 32 | The account pages (Website: account pages, 2026-12-30), where money and work meet: a trial that subscribes keeps its studio, a declined card is said o |
| `test_accounts.py` | 14 | Account lifecycle: magic links are single-use and uniform, sessions come from signed cookies, the account page lists the email's purchases, Google rou |
| `test_admin_storage.py` | 24 | Fleet storage on the admin page (user 2026-08-07). |
| `test_audit_fixes.py` | 14 | Regression tests for the 2026-08-02 storefront audit batch: unpaid sessions never fulfill, refunds close the door, canceled services are never abandon |
| `test_cancellation.py` | 18 | Canceling offers the work first, then deletes at once. |
| `test_clock.py` | 13 | The clock: a lapsed trial ends and a failed build is retried without anyone visiting the store, and a healthy studio is never touched by it. |
| `test_db_driver.py` | 6 | The Postgres driver is named, never left to SQLAlchemy's default. |
| `test_door_preview.py` | 7 | The workspace door's render preview (TAKE_ACTIONS S1). |
| `test_fleet_autoupdate.py` | 5 | The fleet updates itself when a push deploys the storefront (user ruling 2026-08-12: "update automatically when you push changes"). |
| `test_fulfillment.py` | 3 | Fulfillment invariants: idempotency on stripe_session_id, detached-safe returns, and Stripe-shaped (attribute-only, no dict .get()) field access. |
| `test_mail_paths.py` | 14 | Mail, end to end — the send path and the receive path. |
| `test_offline_guard.py` | 3 | Every storefront test file imports _offline, so no test reaches the network. |
| `test_pipeline.py` | 3 | The /pipeline page: static, always 200, and its provenance claims stay tied to the real Beltminers record (STORE_DESIGN_SYSTEM §6 — true numbers). |
| `test_provisioner.py` | 11 | Provisioning invariants: cloud fulfillment queues a workspace; reconcile converges PENDING → ACTIVE exactly once with a configured Railway; missing co |
| `test_purchase_email_case.py` | 3 | A purchase belongs to its buyer however they typed their address. |
| `test_recovery_and_export.py` | 7 | Tier A invariants: every old way back in still leads somewhere, legal pages exist, the entitlement export hides without its token and never leaks with |
| `test_seo.py` | 6 | SEO pass (user request 2026-08-03): public pages carry full head metadata and structured data; private/transactional pages and every tenant host say n |
| `test_site_text.py` | 11 | Owner page-text rewrites (debug tool 2026-08-03): public reads — the overrides ARE the page copy — but writes exist only for signed-in OWNER_EMAILS ac |
| `test_store_images.py` | 4 | Responsive marketing imagery — the storefront must not serve raw stills. |
| `test_store_tokens.py` | 30 | Store token contracts (design-verify step 4 for `storefront/`). |
| `test_tenant_proxy.py` | 11 | The wildcard tenant router: studio hosts proxy to their tenant's railway service, storefront hosts pass through, unknown studios get a stated 404, and |
| `test_trials.py` | 48 | Trials, both kinds. |


## What is deliberately not covered

- **Model output quality.** No test asserts that a bible reads well or a
  render looks right; that is the user's judgement and the reason the
  product exists. What IS tested is everything measurable around it —
  that a prompt contains what it claims, that a set of colours is
  actually distinct, that a citation exists in the screenplay.
- **Live provider calls.** Every engine is faked. A test that spends
  money is a test nobody runs.
- **Pixel-perfect layout.** Captured and reviewed by eye through the
  `/design-verify` loop; only token contracts, contrast ratios and
  structural facts are asserted mechanically.

## Known flake

One storefront provisioner test can reach the real network through the
`_domain_serves` probe when a row's `url` and `railway_url` diverge — seen
once. Stub it if it recurs.
