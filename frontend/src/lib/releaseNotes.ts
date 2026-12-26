/**
 * What changed in each version of the phone app, newest first. It ships inside the app, so
 * "What's new" works without internet. A test fails when the app's version has no notes here.
 */
export type Notes = { version: string; items: [title: string, text: string][] };

export const NOTES: Notes[] = [
  {
    version: '1.0.9',
    items: [
      ['Fairy', '울트론 화면 그대로, 이름은 Fairy. 색은 설정에서 고릅니다.'],
      ['Fairy 지식 뇌', '가운데에 메인 PC의 Obsidian 노트·배운 것·직원·업무가 뉴런처럼 뜹니다. 명령이 닿는 지식에 불이 켜집니다.'],
      ['메인 PC 현황', '위쪽 모니터 버튼: 메인 PC가 하는 일과 화면을 실시간으로 봅니다. 명령은 평소처럼 말하면 메인 PC가 합니다.'],
    ],
  },
  {
    version: '1.0.7',
    items: [
      ['Routines', 'One phrase does several things. Say “When I say movie time, volume 40 and open Netflix”. Then just say “Movie time”.'],
      ['Teach Ultron a task', 'Say “Let me teach you to …” and do it once in any app. Ultron repeats it when you ask, without an AI. It asks before it sends, buys or deletes, and never learns passwords.'],
      ['Pilot with only a Google key', 'When Google’s first AI is overloaded, Pilot asks a second one.'],
      ['Clearer errors', 'Pilot says which error stopped it.'],
      ['Fixed', 'Ultron no longer reads its own rules out loud.'],
    ],
  },
  {
    version: '1.0.6',
    items: [
      ['Updates from inside the app', 'Ultron tells you when a new version is out and installs it when you say so. Look yourself in Settings, About and help.'],
      ['New Settings', 'Every topic has its own page. Your AI keys are under AI and keys.'],
      ['The voice you choose', 'Male or female now also applies when Ultron speaks with your phone’s own voices.'],
      ['Your language', 'Ultron answers in the language you speak, English or Hindi.'],
      ['Your own look', 'The neural orb is the default. Choose another in Settings, Look and theme, or say “humanoid mode” and “orb mode”.'],
      ['A quicker Pilot', 'It opens the app you name at once and no longer waits for a busy AI at every step. It also swipes through video feeds and does every part of a longer request.'],
      ['Fixed', 'The humanoid no longer stays black on phones short of memory, and the chat never claims it took a picture or sent a message.'],
    ],
  },
  {
    version: '1.0.4',
    items: [
      ['Pilot works inside apps', 'It taps, scrolls and writes, and asks before it posts, sends, buys or deletes.'],
      ['Answers without your PC', 'Weather, news and web search.'],
      ['Memory', 'Say “Remember that I park on level 3”. Later ask “Where did I park?”'],
      ['Timers, alarms and reminders', 'They also work when your clock app only takes alarms.'],
    ],
  },
  {
    version: '1.0.3',
    items: [['Instant commands', 'Alarms, timers, music, volume, flashlight, calls and opening apps, without an AI key.']],
  },
  {
    version: '1.0.2',
    items: [
      ['Pilot', 'Tap the crosshair and say what to do. Ultron taps and types for you.'],
      ['Safer keys', 'Your AI keys are encrypted on the phone.'],
    ],
  },
  {
    version: '1.0.1',
    items: [['Ultron on your phone', 'Talk, type or show it something with the camera. On its own, or linked to your PC.']],
  },
];

const SEEN = 'ultron.notes.seen';

/** The notes to show once after an update. A first install has nothing to compare, so it gets none. */
export function unseenNotes(version: string): Notes | null {
  const mine = version.split('-')[0];
  if (!mine || localStorage.getItem(SEEN) === mine) return null;
  const usedBefore = localStorage.getItem(SEEN) || localStorage.getItem('ultron.setup') || localStorage.getItem('ultron.settings');
  const notes = NOTES.find((n) => n.version === mine);
  if (usedBefore && notes) return notes;
  notesSeen(mine);
  return null;
}
export const notesSeen = (version: string) => localStorage.setItem(SEEN, version.split('-')[0]);
