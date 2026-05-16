/**
 * ============================================================
 *  CONTACT PAGE CONFIGURATION
 *  Edit this file to update all contact info on the Contact Us page.
 *  No other files need to be changed.
 * ============================================================
 */

/**
 * RECEIVING EMAIL
 * ─────────────────────────────────────────────────────
 * The email address shown on the Contact page AND where Formspree
 * sends submission notifications.
 *
 * When you change this:
 *   1. Update the value below
 *   2. Also update it in Formspree dashboard:
 *      https://formspree.io -> your form -> Settings -> Notifications -> Email To
 */
export const CONTACT_EMAIL = 'support@safecapitai.com'; // change here

/**
 * FORMSPREE SETUP (for receiving contact form submissions)
 * ─────────────────────────────────────────────────────────
 * 1. Go to https://formspree.io and sign up
 * 2. Click "+ New Form", give it a name (e.g. "SafeCapitAI Contact")
 * 3. Copy the form ID from the endpoint (e.g. "mvzloykq" from "https://formspree.io/f/mvzloykq")
 * 4. Paste it below - that's all!
 */
export const FORMSPREE_ID = 'mvzloykq'; // change here

export const CONTACT_INFO = [
  {
    type: 'phone',        // do not change
    label: 'Phone',
    value: '+1 (800) 123-4567',
    sub: 'Mon-Sat, 24 hours',
    href: 'tel:+18001234567', // keep in sync with value above (digits only)
  },
  {
    type: 'email',        // do not change
    label: 'Email',
    value: CONTACT_EMAIL, // driven by CONTACT_EMAIL above
    sub: 'We reply within 24 hours',
    href: `mailto:${CONTACT_EMAIL}`, // auto-synced, no need to edit
  },
  {
    type: 'fax',          // do not change
    label: 'Fax',
    value: '+1 (800) 765-4321',
    sub: 'Available Mon-Fri',
    href: null,           // fax has no clickable link; set to null
  },
];

export const SOCIAL_INFO = [
  {
    platform: 'twitter',    // do not change
    label: 'Twitter / X',
    handle: '@safecapitai',
    href: 'https://twitter.com/safecapitai',
  },
  {
    platform: 'instagram',  // do not change
    label: 'Instagram',
    handle: '@getsafecapitai',
    href: 'https://instagram.com/getsafecapitai',
  },
  {
    platform: 'linkedin',   // do not change
    label: 'LinkedIn',
    handle: '',             // paste handle here when ready (e.g. "linkedin.com/company/safecapitai")
    href: '',               // paste full URL here when ready
  },
  {
    platform: 'github',     // do not change
    label: 'GitHub',
    handle: '',             // paste handle here when ready (e.g. "github.com/safecapitai")
    href: '',               // paste full URL here when ready
  },
  {
    platform: 'discord',    // do not change
    label: 'Discord',
    handle: '',             // paste invite handle here when ready (e.g. "discord.gg/safecapitai")
    href: '',               // paste full URL here when ready
  },
];

/**
 * Note shown at the bottom of the right panel.
 */
export const CONTACT_NOTE =
  'The best way to reach us is via email or our social channels (Mon-Sat, 24 hrs). For urgent matters, please call our support line.';

/** Words to highlight bold/bright inside CONTACT_NOTE */
export const CONTACT_NOTE_HIGHLIGHTS = ['email or our social channels'];
