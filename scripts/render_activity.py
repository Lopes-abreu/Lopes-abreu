"""Generate public profile graphics from GitHub's contribution API."""

import json
import math
import subprocess
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path


BG = '#121416'
PANEL = '#1B1E20'
BORDER = '#2C3337'
TEXT = '#E4E7E8'
MUTED = '#9CA5AA'
ACCENT = '#BFC8CE'
COLORS = ['#212529', '#394147', '#59636A', '#839199', '#BFC8CE']
LEVELS = {'NONE': 0, 'FIRST_QUARTILE': 1, 'SECOND_QUARTILE': 2,
          'THIRD_QUARTILE': 3, 'FOURTH_QUARTILE': 4}
MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

QUERY = '''
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    annual: contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    recent: contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      commitContributionsByRepository(maxRepositories: 100) {
        repository { isPrivate }
        contributions(first: 100) {
          nodes { occurredAt commitCount }
          pageInfo { hasNextPage }
        }
      }
    }
  }
}
'''


def fetch(login, now):
    start = (now - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
    query = {'query': QUERY, 'variables': {
        'login': login, 'from': start.isoformat(), 'to': now.isoformat(),
    }}
    process = subprocess.run(['gh', 'api', 'graphql', '--input', '-'],
                             input=json.dumps(query), capture_output=True,
                             text=True, encoding='utf-8', check=True)
    response = json.loads(process.stdout)
    if response.get('errors') or not response.get('data', {}).get('user'):
        raise RuntimeError('Não foi possível consultar as contribuições do GitHub.')
    return response['data']['user']


def text(x, y, value, size=14, color=TEXT, weight=400, anchor='start'):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{color}">{escape(str(value))}</text>')


def rectangle(x, y, width, height, fill=PANEL, stroke='none', radius=0):
    return (f'<rect x="{x}" y="{y}" width="{width}" height="{height}" '
            f'rx="{radius}" fill="{fill}" stroke="{stroke}"/>')


def line(x1, y1, x2, y2):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{BORDER}"/>'


def svg(title, contents, height):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" '
            f'viewBox="0 0 1000 {height}" role="img" aria-labelledby="title" '
            f'font-family="-apple-system,Segoe UI,Ubuntu,Arial,sans-serif">'
            f'<title id="title">{escape(title)}</title>'
            + rectangle(0.5, 0.5, 999, height - 1, BG, BORDER, 8)
            + ''.join(contents) + '</svg>\n')


def number(value):
    return f'{value:,}'.replace(',', '.')


def streaks(counts, today):
    longest = run = 0
    for timestamp in sorted(counts):
        run = run + 1 if counts[timestamp] > 0 else 0
        longest = max(longest, run)
    current = 0
    current_day = today if counts.get(today, 0) else today - timedelta(days=1)
    while counts.get(current_day, 0):
        current += 1
        current_day -= timedelta(days=1)
    return current, longest


def recent_public_commits(data):
    commits = defaultdict(int)
    for entry in data['commitContributionsByRepository']:
        if entry['repository']['isPrivate']:
            continue
        contribution = entry['contributions']
        if contribution['pageInfo']['hasNextPage']:
            raise RuntimeError('A API retornou uma lista parcial de commits diários.')
        for node in contribution['nodes']:
            if node is not None:
                commits[date.fromisoformat(node['occurredAt'][:10])] += node['commitCount']
    return commits


def chart(values, dates, x, y, width, height, title, fill):
    pieces = [text(x, y, title, 17, ACCENT, 600)]
    maximum = max(values, default=0)
    magnitude = 10 ** max(0, len(str(maximum)) - 1)
    top = max(2, math.ceil(maximum / magnitude) * magnitude)
    top += top % 2
    plot_x, plot_y = x + 37, y + 21
    plot_width, plot_height = width - 44, height - 47
    for fraction in (0, 0.5, 1):
        tick = plot_y + plot_height - plot_height * fraction
        pieces.extend([line(plot_x, tick, plot_x + plot_width, tick),
                       text(plot_x - 7, tick + 4, number(round(top * fraction)), 11, MUTED, anchor='end')])
    step = plot_width / len(values)
    for index, value in enumerate(values):
        bar = value / top * plot_height
        if value:
            pieces.append(rectangle(round(plot_x + index * step + 2, 2),
                                    round(plot_y + plot_height - bar, 2),
                                    round(max(1, step - 4), 2), round(max(1, bar), 2), fill, radius=2))
    for index in (0, 7, 14, 21, len(dates) - 1):
        position = plot_x + index * step + step / 2
        anchor = 'start' if index == 0 else 'end' if index == len(dates) - 1 else 'middle'
        pieces.append(text(round(position, 2), plot_y + plot_height + 16,
                           dates[index].strftime('%d/%m'), 11, MUTED, anchor=anchor))
    return pieces


def render_activity(data, today):
    annual = data['annual']
    calendar = annual['contributionCalendar']
    counts = {date.fromisoformat(day['date']): day['contributionCount']
              for week in calendar['weeks'] for day in week['contributionDays']}
    current, longest = streaks(counts, today)
    days = [today - timedelta(days=i) for i in range(29, -1, -1)]
    commits = recent_public_commits(data['recent'])
    metrics = [(number(calendar['totalContributions']), 'Contribuições · 12 meses'),
               (number(annual['totalCommitContributions']), 'Commits públicos · 12 meses'),
               (f'{current} dias', 'Sequência atual'),
               (f'{longest} dias', 'Maior sequência · 12 meses')]
    parts = []
    for index, (value, label) in enumerate(metrics):
        x = 22 + index * 240
        parts.extend([rectangle(x, 20, 232, 69, PANEL, BORDER, 6),
                      text(x + 13, 49, value, 27, TEXT, 650),
                      text(x + 13, 71, label, 12, MUTED)])
    parts += chart([counts.get(day, 0) for day in days], days, 27, 123, 465, 170,
                   'Contribuições · últimos 30 dias', ACCENT)
    parts += chart([commits.get(day, 0) for day in days], days, 514, 123, 458, 170,
                   'Commits públicos · últimos 30 dias', '#839199')
    parts += [line(500, 108, 500, 294),
              text(27, 317, f'{number(annual["restrictedContributionsCount"])} contribuições privadas anonimizadas no período', 12, MUTED),
              text(973, 317, 'GitHub · ' + today.strftime('%d/%m/%Y'), 12, MUTED, anchor='end')]
    return svg('Estatísticas de contribuições e gráficos dos últimos 30 dias', parts, 334)


def render_calendar(data):
    weeks = data['annual']['contributionCalendar']['weeks']
    parts = [text(26, 29, 'Calendário de contribuições · 12 meses', 17, ACCENT, 600)]
    step = min(17, 920 / len(weeks))
    cell = step - 3
    seen_months = set()
    last_label = -3
    for column, week in enumerate(weeks):
        for day in week['contributionDays']:
            timestamp = date.fromisoformat(day['date'])
            key = timestamp.year, timestamp.month
            x = round(53 + column * step, 2)
            if key not in seen_months:
                seen_months.add(key)
                if column - last_label >= 2:
                    parts.append(text(x, 51, MONTHS[timestamp.month - 1], 10, MUTED))
                    last_label = column
            row = (timestamp.weekday() + 1) % 7
            parts.append(rectangle(x, round(60 + row * step, 2), round(cell, 2), round(cell, 2),
                                   COLORS[LEVELS[day['contributionLevel']]], radius=2))
    for row, label in ((1, 'seg'), (3, 'qua'), (5, 'sex')):
        parts.append(text(26, round(60 + row * step + cell * .76, 2), label, 10, MUTED))
    parts.append(text(817, 190, 'Menos', 11, MUTED, anchor='end'))
    for index, color in enumerate(COLORS):
        parts.append(rectangle(825 + 16 * index, 180, 12, 12, color, radius=2))
    parts.append(text(910, 190, 'Mais', 11, MUTED))
    return svg('Calendário anual de contribuições do GitHub', parts, 205)


def main():
    if len(sys.argv) != 3:
        raise SystemExit('Uso: render_activity.py USUARIO DIRETORIO')
    login, destination = sys.argv[1:]
    now = datetime.now(timezone.utc)
    data = fetch(login, now)
    target = Path(destination)
    target.mkdir(parents=True, exist_ok=True)
    (target / 'atividade.svg').write_text(render_activity(data, now.date()), encoding='utf-8')
    (target / 'calendario.svg').write_text(render_calendar(data), encoding='utf-8')


if __name__ == '__main__':
    main()
