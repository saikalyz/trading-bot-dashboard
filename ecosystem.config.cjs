module.exports = {
  apps: [
    {
      name: 'trading-bot',
      script: '/usr/local/bin/python',
      args: '-m uvicorn api.server:app --host 0.0.0.0 --port 3000 --log-level warning',
      cwd: '/home/user/webapp',
      env: {
        PYTHONPATH: '/home/user/webapp',
      },
      watch: false,
      instances: 1,
      exec_mode: 'fork',
    }
  ]
}
