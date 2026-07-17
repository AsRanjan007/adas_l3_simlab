/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Automotive dashboard palette (matches the project banner).
        panel: '#0d1522',
        panel2: '#111c2e',
        edge: '#1e2c42',
        accent: '#2f9bff',    // active automation (blue)
        safe: '#39d98a',      // available / safe (green)
        caution: '#f5c451',   // caution (amber)
        prepare: '#ff9f43',   // takeover preparation (orange)
        danger: '#ff5a5f',    // critical / emergency (red)
        muted: '#7b8aa3',     // unavailable (grey)
      },
      fontFamily: {
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
}
