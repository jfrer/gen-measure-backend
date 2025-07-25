import re
import sys
import requests
import shutil
import os
from bs4 import BeautifulSoup

NUM_URL = "https://www.netzwerk-universitaetsmedizin.de"

PUBS_URL = NUM_URL + "/media/publikationen"

def getDownloadUrl(soup: BeautifulSoup):
    download_tag = soup.find('a', href=re.compile('downloadXml'))
    if (not download_tag):
        return None
    return NUM_URL + str(download_tag['href'])

def downloadXML(download_url: str):
    script_dir = os.path.dirname(os.path.realpath('__file__'))
    file_path = os.path.join(script_dir, 'import/num_publications.xml')
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    with requests.get(download_url, stream=True) as r:
        with open(file_path, 'wb') as f:
            shutil.copyfileobj(r.raw, f, length=16*1024*1024)
    return

def main():
    res = requests.get(PUBS_URL)
    text = res.text
    soup = BeautifulSoup(text, 'lxml')
    download_url = getDownloadUrl(soup)
    print("Download URL:", download_url)
    if (download_url):
        print("Downloading...")
        downloadXML(download_url)
        print("Download complete")

if __name__ == '__main__':
    sys.exit(main())
