BOT_TOKEN = "token_from_BotFather"
QBITTORRENT_HOST = "127.0.0.1"
QBITTORRENT_PORT = 8080
QBITTORRENT_USER = "admin"
QBITTORRENT_PASS = "adminadmin"
MIN_FREE_MB = 1024  # safety margin for disk guard (in MB)
FILTER_LOGS = True # telegram print logs every 10 seconds with getUpdates. Set to True to filter them out on the log file

# Authorized users (Telegram user IDs)
AUTHORIZED_USERS_ID = [123456788,
                       123456789]
NUM_ADMINS = 1  # Number of admin users (the first N in the list)

DOWNLOAD_PATHS = {
    "film": "/home/user/Download/film",
    "tv": "/home/user/Download/serieTV",
}