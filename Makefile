.PHONY: test test-phone sync check-sync

test:
	python -m pytest tests/ -q

test-phone:
	python -m pytest tests/test_phone_build_source.py tests/test_phone_appearance.py tests/test_local_brain.py -q

sync:
	python scripts/sync_phone_zip.py

check-sync:
	python scripts/sync_phone_zip.py --check

help:
	@echo "Targets: test, test-phone, sync, check-sync"
