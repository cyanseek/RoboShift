# Open-RMF source notice

This directory includes unmodified files from the Open-RMF contributors’ [rmf_api_msgs](https://github.com/open-rmf/rmf_api_msgs/tree/c80262b7da536d659dd97191b80133053bd1a12d) repository, revision `c80262b7da536d659dd97191b80133053bd1a12d`. Its [package declaration](https://github.com/open-rmf/rmf_api_msgs/blob/c80262b7da536d659dd97191b80133053bd1a12d/rmf_api_msgs/package.xml#L9) identifies the Apache License 2.0. Keep the bundled [upstream license](upstream/LICENSE.md) and this notice with these files. The pinned tree contains no separate NOTICE file.

| Included, under `upstream/` | Pinned origin |
| --- | --- |
| `LICENSE.md` | [License](https://github.com/open-rmf/rmf_api_msgs/blob/c80262b7da536d659dd97191b80133053bd1a12d/LICENSE.md) |
| `rmf_api_msgs/samples/task_state/multi_dropoff_delivery.json` | [State example](https://github.com/open-rmf/rmf_api_msgs/blob/c80262b7da536d659dd97191b80133053bd1a12d/rmf_api_msgs/samples/task_state/multi_dropoff_delivery.json) |
| `rmf_api_msgs/samples/task_log/multi_dropoff_delivery.json` | [Log example](https://github.com/open-rmf/rmf_api_msgs/blob/c80262b7da536d659dd97191b80133053bd1a12d/rmf_api_msgs/samples/task_log/multi_dropoff_delivery.json) |
| `rmf_api_msgs/schemas/{task_state,task_log,error,log_entry}.json` | [Task state](https://github.com/open-rmf/rmf_api_msgs/blob/c80262b7da536d659dd97191b80133053bd1a12d/rmf_api_msgs/schemas/task_state.json), [task log](https://github.com/open-rmf/rmf_api_msgs/blob/c80262b7da536d659dd97191b80133053bd1a12d/rmf_api_msgs/schemas/task_log.json), [error](https://github.com/open-rmf/rmf_api_msgs/blob/c80262b7da536d659dd97191b80133053bd1a12d/rmf_api_msgs/schemas/error.json), [log entry](https://github.com/open-rmf/rmf_api_msgs/blob/c80262b7da536d659dd97191b80133053bd1a12d/rmf_api_msgs/schemas/log_entry.json) |

The local [manifest](upstream/manifest.json) records each upstream Git blob ID and SHA-256 digest. Tests verify these bytes offline. Schema identifiers containing `/main/` are unchanged. The reader makes no network requests.

The adapter, tests, binding format, synthetic evidence and generated reports are local examples. The reports summarize upstream state. The synthetic example modifies a copy in memory to mark the first drop-off complete. Neither the example nor any generated result is an upstream report.

The external evidence example uses a subset of fields described in [IngestorRequest](https://github.com/open-rmf/rmf_internal_msgs/blob/5465c603b9b6bfb80549d36cd2ba65dc73c98fe6/rmf_ingestor_msgs/msg/IngestorRequest.msg), [IngestorRequestItem](https://github.com/open-rmf/rmf_internal_msgs/blob/5465c603b9b6bfb80549d36cd2ba65dc73c98fe6/rmf_ingestor_msgs/msg/IngestorRequestItem.msg) and [IngestorResult](https://github.com/open-rmf/rmf_internal_msgs/blob/5465c603b9b6bfb80549d36cd2ba65dc73c98fe6/rmf_ingestor_msgs/msg/IngestorResult.msg), from `rmf_internal_msgs` revision `5465c603b9b6bfb80549d36cd2ba65dc73c98fe6`. Those message definitions are linked only. No ROS middleware is included. No Open-RMF review or endorsement is implied.
