# Known Limitations

This page lists important limitations in the running implementation on `main`.
The workarounds apply until the implementation changes.

## File Support

### Legacy Excel Files

Adapt can discover and read each sheet in a legacy `.xls` workbook. The API,
schema, search index, and DataTables UI support these sheets.

Legacy `.xls` sheets are read-only. A `POST`, `PATCH`, or `DELETE` request
returns `405`. Before you modify a legacy sheet through Adapt, convert the
workbook to `.xlsx`. This restriction prevents formula and
workbook-feature loss.

For `.xlsx` mutations, Adapt preserves formulas and native values in unchanged
fields. Browser edits submit only changed fields. An API update that supplies
a formula field replaces that field with the supplied value.

## Dataset Writes

### Write-Level Row Security

`Plugin.filter_for_user()` filters direct dataset reads. When a plugin
overrides this hook, the shared mutation path rejects writes with `403`.
The generated UI hides write controls. This prevents a filtered view from
replacing the complete file and deleting hidden rows.

If a plugin requires row-level write authorization, implement and test a
custom write path. Shared search excludes datasets with a custom row filter
because its index cannot enforce per-user row permissions.

## Package Versions

The repository can contain changes that are newer than the published
`adapt-server` package on PyPI. When you compare behavior with this manual,
record the source commit or installed package version.

## MCP request size

MCP Streamable HTTP POST bodies larger than 4 MiB return HTTP 413. This limit
comes from the MCP Python SDK. Use the REST API for larger dataset writes.

## MCP tracing

The MCP Python SDK depends on `opentelemetry-api` and can create spans. Adapt
does not install an OpenTelemetry SDK or exporter, so those spans are discarded.

## Helm resource names

The Helm chart `fullname` helper collapses to the release name when that
name contains `adapt`. `helm install myadapt` therefore names the Service
`myadapt`, not `myadapt-adapt`. This is name shortening only. Server and
bootstrap pods set `enableServiceLinks: false`, so a release named `adapt`
does not inject `ADAPT_PORT` from the Service.

## Related Guides

- [Installation](installation.md)
- [API Reference](api_reference.md)
- [Admin Guide](admin_guide.md)
- [Security](security.md)
- [Configuration](configuration.md)
- [Plugin Development](plugin_development.md)
- [Architecture](architecture.md)
- [Troubleshooting](troubleshooting.md)

Manual navigation: [Previous: Troubleshooting](troubleshooting.md) | [Index](index.md) | [Next: Deployment](deployment.md)
