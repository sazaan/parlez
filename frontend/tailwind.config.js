/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        wine: '#7C2D3F',
        'wine-deep': '#5E2130',
        gold: '#C0934A',
        'gold-soft': '#E9CD97',
        cream: '#FDFBF7',
        ink: '#1D1815'
      }
    }
  },
  plugins: []
};
