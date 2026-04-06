"""
Email sender for the daily Angola newspaper briefing.

Sends an HTML email to the configured recipient with:
  - A summary table of matched pages
  - Inline screenshot thumbnails (as attachments with CID references)
  - Full Chinese translation of each relevant page
"""
from __future__ import annotations

import logging
import smtplib
import time
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List

from angola_agent import config
from angola_agent.ocr_translate import PageAnalysis

logger = logging.getLogger(__name__)


def _build_html(edition_date: str, analyses: List[PageAnalysis]) -> str:
    """Build the HTML body of the briefing email."""

    def page_section(a: PageAnalysis, cid: str) -> str:
        snippets_html = ""
        for i, snippet in enumerate(a.relevant_snippets, 1):
            snippets_html += f"<li><em>{snippet}</em></li>"

        return f"""
        <div style="border:1px solid #d4a017; border-radius:8px; padding:16px;
                    margin-bottom:24px; background:#fffdf0;">
          <h3 style="color:#7a5c00; margin-top:0;">
            第 {a.page_number} 页 &nbsp;·&nbsp; Page {a.page_number}
          </h3>
          <!-- Screenshot thumbnail -->
          <div style="text-align:center; margin:12px 0;">
            <img src="cid:{cid}" alt="Page {a.page_number}"
                 style="max-width:100%; border:1px solid #ccc; border-radius:4px;" />
          </div>
          <!-- Portuguese excerpts -->
          <h4 style="color:#555;">葡语原文片段 (Excertos em português)</h4>
          <ul style="color:#333; line-height:1.7;">{snippets_html}</ul>
          <!-- Chinese translation -->
          <h4 style="color:#1a5276;">中文译文</h4>
          <div style="background:#eaf4ff; padding:12px; border-radius:4px;
                      color:#1a3a5c; line-height:1.8; white-space:pre-wrap;">{a.chinese_translation}</div>
        </div>
        """

    if not analyses:
        body_content = """
        <div style="text-align:center; padding:40px; color:#888;">
          <h2>今日未发现相关石油天然气招标信息</h2>
          <p>No oil &amp; gas tender notices found in today's edition.</p>
        </div>
        """
    else:
        sections = "".join(
            page_section(a, f"page_{a.page_number}") for a in analyses
        )
        count = len(analyses)
        body_content = f"""
        <div style="background:#e8f8e8; border-radius:6px; padding:12px;
                    margin-bottom:20px; color:#1e6b1e; font-size:15px;">
          共发现 <strong>{count}</strong> 页含有石油天然气招标相关信息。
          Found <strong>{count}</strong> page(s) with relevant O&amp;G content.
        </div>
        {sections}
        """

    return f"""
    <!DOCTYPE html>
    <html lang="zh">
    <head>
      <meta charset="utf-8" />
      <style>
        body {{ font-family: 'Helvetica Neue', Arial, sans-serif;
               background: #f5f5f5; margin: 0; padding: 0; }}
        .container {{ max-width: 860px; margin: 0 auto; background: #fff;
                      padding: 24px 32px; }}
        h1 {{ color: #c0392b; border-bottom: 2px solid #c0392b;
              padding-bottom: 8px; }}
        h2 {{ color: #2c3e50; }}
      </style>
    </head>
    <body>
      <div class="container">
        <h1>安哥拉日报 · 石油天然气招标简报</h1>
        <h2>Jornal de Angola – Briefing de Licitações Petrolíferas</h2>
        <p style="color:#666;">
          版本日期 / Edição: <strong>{edition_date}</strong>&nbsp;&nbsp;
          生成时间 / Gerado em: <strong>{time.strftime('%Y-%m-%d %H:%M UTC')}</strong>
        </p>
        <hr style="border:none; border-top:1px solid #eee; margin:16px 0;" />
        {body_content}
        <hr style="border:none; border-top:1px solid #eee; margin:24px 0;" />
        <p style="font-size:12px; color:#aaa;">
          本简报由自动化程序生成，仅供参考。<br/>
          This briefing is auto-generated and for reference only.
        </p>
      </div>
    </body>
    </html>
    """


def send_briefing(edition_date: str, analyses: List[PageAnalysis]) -> None:
    """
    Compose and send the daily briefing email.

    Args:
        edition_date: Human-readable edition label.
        analyses:     List of PageAnalysis objects that have relevant content.
                      Can be empty (email will say "no results today").
    """
    if not config.EMAIL_SENDER:
        logger.error("EMAIL_SENDER not configured – cannot send email.")
        return
    if not config.EMAIL_SENDER_PASSWORD:
        logger.error("EMAIL_SENDER_PASSWORD not configured – cannot send email.")
        return

    subject = (
        f"【安哥拉日报】石油天然气招标简报 {edition_date}"
        if analyses
        else f"【安哥拉日报】今日无相关招标信息 {edition_date}"
    )

    msg = MIMEMultipart("related")
    msg["Subject"] = subject
    msg["From"] = config.EMAIL_SENDER
    msg["To"] = config.EMAIL_RECIPIENT

    # HTML alternative
    html_body = _build_html(edition_date, analyses)
    alt_part = MIMEMultipart("alternative")
    plain_text = (
        f"安哥拉日报石油天然气招标简报 – {edition_date}\n"
        f"发现 {len(analyses)} 条相关信息。请查看HTML版本以获取截图和译文。"
    )
    alt_part.attach(MIMEText(plain_text, "plain", "utf-8"))
    alt_part.attach(MIMEText(html_body, "html", "utf-8"))
    msg.attach(alt_part)

    # Attach screenshots as inline images
    for a in analyses:
        cid = f"page_{a.page_number}"
        img_part = MIMEImage(a.screenshot, _subtype="png")
        img_part.add_header("Content-ID", f"<{cid}>")
        img_part.add_header(
            "Content-Disposition", "inline",
            filename=f"page_{a.page_number:03d}.png",
        )
        msg.attach(img_part)

    logger.info(
        "Sending briefing to %s via %s:%d…",
        config.EMAIL_RECIPIENT,
        config.SMTP_HOST,
        config.SMTP_PORT,
    )
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.login(config.EMAIL_SENDER, config.EMAIL_SENDER_PASSWORD)
        smtp.sendmail(
            config.EMAIL_SENDER,
            [config.EMAIL_RECIPIENT],
            msg.as_bytes(),
        )
    logger.info("Briefing sent successfully.")
