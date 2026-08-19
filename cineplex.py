"""Simple Cineplex showtime availability checker.

This script is currently hardcoded to check a single Cineplex movie page
and theatre/date combination. It uses Playwright to render the page and
then inspects the ticket drawer UI and rendered HTML for availability.

Current hardcoded target is set inside `main()`.

Usage:
  python cineplex.py

Requirements:
  - Python 3.8+
  - Playwright installed for the current Python environment
  - `playwright install` run once before first use

The script also saves debug screenshots to `screenshots/` when verbose
mode is enabled, which helps diagnose page interaction or selector issues.
"""

import argparse
import asyncio
import os
from dotenv import load_dotenv
import smtplib
import sys
from email.message import EmailMessage
from datetime import datetime
from playwright.async_api import async_playwright

WAIT_MS = 1500


def date_variants(iso_date: str):
	d = datetime.fromisoformat(iso_date)
	variants = []
	# full month name, e.g. July 31, 2026
	variants.append(f"{d.strftime('%B')} {d.day}, {d.year}")
	# short month, e.g. Jul 31
	variants.append(f"{d.strftime('%b')} {d.day}")
	# ISO
	variants.append(d.strftime('%Y-%m-%d'))
	# numeric month/day
	variants.append(f"{d.month}/{d.day}/{d.year}")
	return [v.lower() for v in variants]


async def click_visible_text(page, label: str, verbose: bool = True):
	if verbose:
		print(f"[DEBUG] looking for visible element with text: {label!r}")
	clicked = await page.evaluate(
		"""
		(label) => {
			const needle = label.toLowerCase();
			const candidates = Array.from(document.querySelectorAll('button, a, [role="button"]'));
			for (const el of candidates) {
				const text = (el.innerText || '').trim().toLowerCase();
				if (!text || !text.includes(needle)) continue;
				const style = window.getComputedStyle(el);
				const rect = el.getBoundingClientRect();
				if (rect.width < 1 || rect.height < 1 || style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) continue;
				try { el.click(); return true; } catch { continue; }
			}
			return false;
		}
		""",
		label,
	)
	if verbose:
		print(f"[DEBUG] click {label!r} -> {'success' if clicked else 'not found'}")
	return clicked


async def save_debug_screenshot(page, name: str, verbose: bool = True):
	if not verbose:
		return
	os.makedirs('screenshots', exist_ok=True)
	path = f'screenshots/{name}.png'
	try:
		await page.screenshot(path=path, full_page=True)
		print(f"[DEBUG] saved {path}")
	except Exception as exc:
		print('[DEBUG] screenshot failed:', exc)


async def accept_cookies(page, verbose: bool = True):
	if await page.locator('#onetrust-accept-btn-handler').count() > 0:
		if verbose:
			print('[DEBUG] accepting cookie consent')
		await page.locator('#onetrust-accept-btn-handler').click(force=True)
		await page.wait_for_timeout(1000)


async def check_showtimes(url: str, theatre: str, iso_date: str, timeout: int = 20000, verbose: bool = False):
	theatre_l = theatre.lower()
	date_variants_l = date_variants(iso_date)

	async with async_playwright() as p:
		browser = await p.chromium.launch(headless=True)
		page = await browser.new_page()
		try:
			await page.goto(url, wait_until='networkidle', timeout=timeout)
		except Exception:
			await page.goto(url, timeout=timeout)

		await page.wait_for_timeout(1200)
		await accept_cookies(page, verbose)
		await save_debug_screenshot(page, 'after_load', verbose)

		if await click_visible_text(page, 'Tickets', verbose):
			await page.wait_for_timeout(WAIT_MS)
		elif await click_visible_text(page, 'Get Tickets', verbose):
			await page.wait_for_timeout(WAIT_MS)
		else:
			if verbose:
				print('[DEBUG] no tickets drawer button found')

		if await click_visible_text(page, 'Movie', verbose):
			await page.wait_for_timeout(WAIT_MS)
			await save_debug_screenshot(page, 'after_click_movie_filter', verbose)
			await click_visible_text(page, 'The Odyssey', verbose)
			await page.wait_for_timeout(WAIT_MS)
			await save_debug_screenshot(page, 'after_select_movie', verbose)

		if await click_visible_text(page, 'THEATRE', verbose):
			await page.wait_for_timeout(WAIT_MS)
			await save_debug_screenshot(page, 'after_click_theatre_filter', verbose)
			await click_visible_text(page, theatre, verbose)
			await page.wait_for_timeout(WAIT_MS)
			await save_debug_screenshot(page, 'after_select_theatre', verbose)

		date_selected = False
		if await click_visible_text(page, 'DATE', verbose):
			await page.wait_for_timeout(WAIT_MS)
			for dv in date_variants_l:
				if await click_visible_text(page, dv, verbose):
					date_selected = True
					await page.wait_for_timeout(WAIT_MS)
					await save_debug_screenshot(page, f'after_select_date_{dv.replace(" ","_")}', verbose)
					break
			if not date_selected and verbose:
				available_dates = await page.evaluate(
					"""
					() => Array.from(document.querySelectorAll('button'))
						.map(el => el.innerText.trim())
						.filter(text => text && /\\b(January|February|March|April|May|June|July|August|September|October|November|December) \\d{1,2}, \\d{4}\\b/.test(text))
						.slice(0, 40)
				""",
				)
				print('[DEBUG] visible date options:', available_dates)

		content = (await page.content()).lower()
		found_theatre = theatre_l in content
		found_date = any(d in content for d in date_variants_l)
		showtime_count = await page.evaluate(
			"""
			() => Array.from(document.querySelectorAll('button'))
				.filter(el => /\\d{1,2}:\\d{2}\\s*(AM|PM)/i.test(el.innerText))
				.length
			""",
		)

		if verbose:
			print('\n[DEBUG] date variants to check:', date_variants_l)
			print('[DEBUG] theatre (lower):', theatre_l)
			print(f"[DEBUG] found_theatre: {found_theatre}, found_date: {found_date}, date_selected: {date_selected}, showtime_count: {showtime_count}")

			if found_theatre:
				idx = content.find(theatre_l)
				start = max(0, idx - 80)
				end = min(len(content), idx + 80)
				print('[DEBUG] theatre match snippet:', content[start:end].replace('\n', ' '))

			for d in date_variants_l:
				if d in content:
					idx = content.find(d)
					start = max(0, idx - 80)
					end = min(len(content), idx + 80)
					print(f"[DEBUG] date variant '{d}' found snippet:", content[start:end].replace('\n', ' '))

		await browser.close()

		return found_theatre and (found_date or date_selected) and showtime_count > 0


def main():
	# Hardcoded request per user: Odyssey movie, SilverCity Riverport Cinemas, Aug 21 (current year)
	url = "https://www.cineplex.com/movie/the-odyssey?openTM=true"
	theatre = "SilverCity Riverport Cinemas"
	date = f"{datetime.now().year}-08-21"

	print(f"Checking showtimes for '{theatre}' on {date} — {url}")

	try:
		datetime.fromisoformat(date)
	except Exception:
		print('Error: internal hardcoded date is invalid')
		return

	ok = asyncio.run(check_showtimes(url, theatre, date, verbose=False))
	if ok:
		print('AVAILABLE')
		sys.stdout.flush()

		# Hardcoded Gmail alert parameters
		email_from =  os.getenv("EMAIL_FROM")
		email_to = os.getenv("EMAIL_TO")
		email_password = os.getenv("EMAIL_PASSWORD")

		subject = f"Cineplex: {theatre} - {date} AVAILABLE"
		body = f"Showtimes available for {theatre} on {date}\n\nMovie page: {url}"
		try:
			send_email_gmail(email_from, email_password, email_to, subject, body)
			print('Email sent to', email_to)
			sys.stdout.flush()
		except Exception as e:
			print('Email send failed:', e)
			sys.stdout.flush()
	else:
		print('NOT AVAILABLE')
		sys.stdout.flush()


def send_email(email_from: str, email_to: str, subject: str, body: str,
		   smtp_host: str, smtp_port: int, smtp_user: str, smtp_pass: str, use_tls: bool = True):
	msg = EmailMessage()
	msg['From'] = email_from
	msg['To'] = email_to
	msg['Subject'] = subject
	msg.set_content(body)

	if use_tls:
		# connect then start TLS
		with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
			server.ehlo()
			server.starttls()
			server.ehlo()
			server.login(smtp_user, smtp_pass)
			server.send_message(msg)
	else:
		# SSL (implicit) commonly on port 465
		with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
			server.login(smtp_user, smtp_pass)
			server.send_message(msg)


def send_email_gmail(sender: str, sender_password: str, recipient: str, subject: str, body: str):
	"""Send email using Gmail SMTP and a single app password.

	This keeps the script simple: it always uses smtp.gmail.com:587 with STARTTLS.
	"""
	email_message = f"Subject: {subject}\n\n{body}"
	with smtplib.SMTP('smtp.gmail.com', 587, timeout=20) as server:
		server.ehlo()
		server.starttls()
		server.ehlo()
		server.login(sender, sender_password)
		server.sendmail(sender, recipient, email_message)

if __name__ == '__main__':
	main()
