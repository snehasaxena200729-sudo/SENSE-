// The words of the story intro, one entry per camera stop. `x` is where the
// stop sits along the painted world; `dogX` is where the guide dog comes to rest.
export const STOPS = [
  { id: 'title', x: 0, dogX: -2.15, kicker: 'A story of', heading: 'SENSE',
    text: 'A quiet companion for a home you cannot see.', button: 'Begin the walk' },
  { id: 'remembers', x: 14, dogX: 11.85, kicker: 'Chapter one', heading: 'It remembers',
    text: '“Where are my keys?” On the table, a little to your left.', button: 'Walk on' },
  { id: 'notices', x: 28, dogX: 25.85, kicker: 'Chapter two', heading: 'It notices',
    text: 'The chair has moved since this morning, and Sense says so before you reach it.', button: 'Walk on' },
  { id: 'knows', x: 42, dogX: 39.85, kicker: 'Chapter three', heading: 'It knows who is there',
    text: '“Priya is here, on your right.” Sense names only the people you have introduced.', button: 'Walk on' },
  { id: 'guides', x: 56, dogX: 53.85, kicker: 'Chapter four', heading: 'It guides',
    text: '“Take me to the kitchen.” A few steps straight ahead, then turn right.', button: 'Walk on' },
  { id: 'help', x: 70, dogX: 67.85, kicker: 'Chapter five', heading: 'It calls for help',
    text: '“Help me.” Your family is told at once, with the room you are in.', button: 'Walk home' },
  { id: 'home', x: 84, dogX: 81.85, kicker: 'You are', heading: 'Home',
    text: 'See what Sense has been looking after.', button: 'Enter dashboard' },
];
