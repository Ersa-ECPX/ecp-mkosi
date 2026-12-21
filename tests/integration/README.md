# Integration tests

`qemu/` contains boot, installer, storage, Secure Boot, and fallback checks. Run the suites selected for a device with `scripts/charon test DEVICE SUITE`; list them with `scripts/charon test --list`. Each test also accepts its own arguments when run directly.

`container/` contains the live repository and bundle check. It uses Podman and network access and is run directly as `tests/integration/container/test-bundles-container`.

These checks use built images or live repositories. The fast Charon unit tests remain in `tests/charon/`.
