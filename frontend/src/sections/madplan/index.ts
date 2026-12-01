import { createElement } from 'react';
import type { SectionDef } from '../registry';
import { MadplanAdmin } from './MadplanAdmin';
import './madplan.css';

/** Madplan's administration (0.6.0): Frida - DTU's food composition
    database - for the nutrition, and which Frida food each ingredient is.
    The family plans its dinners on the front page (src/home/Madplan.tsx). */
export const madplanSection: SectionDef = {
  id: 'madplan',
  title: 'Madplan',
  helpId: 'nav.madplan',
  adminOnly: true,
  tabs: [['frida', 'Frida']],
  render: () => createElement(MadplanAdmin),
};
