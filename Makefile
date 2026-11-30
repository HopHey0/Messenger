.PHONY: up smoke test-integration test-component test-component-local test-stack
up:
	python -m scripts.setup_env
	docker compose up --build --wait

smoke:
	python -m scripts.smoke

test-stack:
	python -m scripts.setup_env
	docker compose -p messenger-tests -f docker-compose.yml -f docker-compose.test.yml up --build --wait

test-integration:
	python -m pytest -m integration -ra

test-component:
	python -m pytest -m component -ra --component-containers

test-component-local:
	python -m pytest -m component -ra
