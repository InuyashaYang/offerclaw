/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./app/**/*.{js,ts,jsx,tsx,mdx}'],
  theme: {
    extend: {
      colors: {
        primary: '#1677FF',
        'primary-hover': '#0958D9',
        surface: '#F6F8FA',
      },
    },
  },
  plugins: [],
}
