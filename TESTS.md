# Tests — proxyforge

Every test case in this repository, listed so anyone can see exactly what is verified. No test uses personal data: fixtures are synthetic or generated locally.

Run them yourself:

```bash
python3 -m unittest discover -s tests -t .
```

**39 tests total.**

## tests.test_cli.TestCheckCommand

- `test_input_without_candidates`
- `test_json_summary`
- `test_missing_input_file_is_friendly_error`
- `test_no_working_proxies_exit_1_and_empty_file`
- `test_saves_only_working_proxies`
- `test_with_latency_appends_ms`

## tests.test_cli.TestCliBasics

- `test_count_out_of_range_is_usage_error`
- `test_help`
- `test_sources_json`
- `test_sources_lists_both_protocols`
- `test_version`
- `test_workers_out_of_range_is_usage_error`

## tests.test_cli.TestFetchCommand

- `test_all_sources_failing_is_friendly_error`
- `test_bare_invocation_means_fetch`
- `test_count_caps_candidates_tested`
- `test_seed_makes_sampling_reproducible`

## tests.test_sources.TestCollect

- `test_failed_source_is_skipped_and_reported`
- `test_merges_and_dedupes_across_sources`
- `test_sources_cover_http_and_socks5`
- `test_unknown_protocol_raises`

## tests.test_sources.TestParseCandidates

- `test_dedupes`
- `test_empty_text`
- `test_ignores_junk_blank_and_whitespace`
- `test_parses_ip_port_lines`
- `test_rejects_bad_octets_and_ports`

## tests.test_validate.TestProxyResultDict

- `test_to_dict_rounds_and_nulls`

## tests.test_validate.TestValidateMany

- `test_empty_input`
- `test_keeps_only_working_sorted_by_latency`
- `test_progress_callback_counts`
- `test_real_fixtures_mixed`

## tests.test_validate.TestValidateOneHttp

- `test_dead_proxy_reports_error_not_exception`
- `test_expected_status_is_configurable`
- `test_garbage_response_is_not_working`
- `test_sends_absolute_form_request`
- `test_working_http_proxy`
- `test_wrong_status_is_not_working`

## tests.test_validate.TestValidateOneSocks5

- `test_http_server_is_not_a_socks5_proxy`
- `test_socks5_sends_origin_form_request`
- `test_working_socks5_proxy`
