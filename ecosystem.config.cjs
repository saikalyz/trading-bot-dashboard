module.exports = {
  apps: [
    {
      name: 'trading-api',
      script: '/usr/local/bin/python',
      args: '-m uvicorn api.server:app --host 0.0.0.0 --port 8000 --log-level warning',
      cwd: '/home/user/webapp',
      env: {
        PYTHONPATH: '/home/user/webapp',
      },
      watch: false,
      instances: 1,
      exec_mode: 'fork',
    },
    {
      name: 'trading-frontend',
      script: 'npx',
      args: 'vite preview --host 0.0.0.0 --port 3000',
      cwd: '/home/user/webapp/frontend',
      watch: false,
      instances: 1,
      exec_mode: 'fork',
    }
  ]
}
