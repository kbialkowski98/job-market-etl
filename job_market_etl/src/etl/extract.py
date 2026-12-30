import json
import logging
import time

import requests

from src import config
from src.utils.logger_setup import setup_logger


setup_logger()
logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 15


def extract_jobs() -> dict:
    if not config.API_BASE_URL or not config.API_POST_URL:
        raise ValueError("Brak konfiguracji API_BASE_URL lub API_POST_URL w zmiennych srodowiskowych.")

    payload = json.dumps(
        {
            "criteriaSearch": config.API_PAYLOAD_CRITERIA,
            "pageSize": config.API_PAGE_SIZE,
            "withSalaryMatch": True,
        }
    )

    with requests.Session() as session:
        session.headers.update({"User-Agent": config.USER_AGENT})
        session.headers.update(config.API_CUSTOM_HEADERS)

        logger.info("Zainicjalizowano sesje HTTP.")
        init_response = session.get(config.API_BASE_URL, timeout=REQUEST_TIMEOUT_SECONDS)
        init_response.raise_for_status()
        logger.info("Pobrano ciasteczka z API.")

        all_postings = []
        page = 1

        while True:
            params = {
                "pageFrom": str(page),
                "pageTo": str(page),
                "pageSize": str(config.API_PAGE_SIZE),
                "withSalaryMatch": "true",
                "region": "pl",
                "salaryCurrency": "original",
                "salaryPeriod": "original",
            }

            # Retry: MAX_RETRIES prob, odstep rosnie wykladniczo.
            for attempt in range(config.MAX_RETRIES):
                try:
                    response = session.post(
                        config.API_POST_URL,
                        params=params,
                        data=payload,
                        timeout=REQUEST_TIMEOUT_SECONDS,
                    )
                    response.raise_for_status()
                    logger.info(f"Odpowiedz z API odebrana pomyslnie (strona {page}).")
                    break

                except requests.exceptions.RequestException as e:
                    logger.warning(f"Blad komunikacji z API (proba {attempt + 1}/{config.MAX_RETRIES}): {e}")

                    if attempt == config.MAX_RETRIES - 1:
                        logger.error("Wyczerpano limit prob. Przerwanie skryptu.")
                        if e.response is not None:
                            logger.error(f"Tresc odpowiedzi: {e.response.text}")
                        raise

                    sleep_time = (2 ** attempt) * config.BASE_BACKOFF_SECONDS
                    logger.info(f"Czekam {sleep_time} sekund przed kolejna proba...")
                    time.sleep(sleep_time)

            page_json = response.json()
            postings = page_json.get("postings", [])

            # Pusta strona albo krotka ostatnia strona konczy paginacje.
            if not postings:
                break

            all_postings.extend(postings)
            logger.info(f"Pobrano {len(postings)} ofert pracy ze strony {page}.")

            if len(postings) < config.API_PAGE_SIZE:
                break

            page += 1
            time.sleep(config.REQUEST_DELAY_SECONDS)

    return {"postings": all_postings}
