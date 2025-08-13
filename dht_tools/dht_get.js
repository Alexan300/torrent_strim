const DHT = require('bittorrent-dht')
const bencode = require('bencode')
const nacl = require('tweetnacl')
const crypto = require('crypto')

const seed = Buffer.from(crypto.createHash('sha256').update('DecenTubeDemoIndexerKey').digest())
const kp = nacl.sign.keyPair.fromSeed(seed)
const pub = Buffer.from(kp.publicKey)

if (process.argv.length < 3) {
  console.log('usage: node dht_get.js "<author>"')
  process.exit(1)
}

const author = process.argv[2]
const salt = Buffer.from(`author:${author}`, 'utf8')

const dht = new DHT()

// Улучшенная обработка ошибок и таймаутов
const timeout = setTimeout(() => {
  console.error('DHT GET timeout after 25 seconds')
  dht.destroy()
  process.exit(3)
}, 25000)

dht.listen(() => {
  dht.get({ k: pub, salt }, (err, res) => {
    clearTimeout(timeout)
    if (err) {
      console.error('GET error:', err.message || err)
      dht.destroy()
      process.exit(2)
    }
    if (!res || !res.v) {
      console.error('GET: no value found')
      dht.destroy()
      process.exit(5)
    }
    try {
      const obj = bencode.decode(res.v, 'utf8')
      console.log(JSON.stringify({ 
        ok: true, 
        value: obj,
        timestamp: Date.now()
      }, null, 2))
    } catch (decodeErr) {
      console.error('Decode error:', decodeErr.message || decodeErr)
      dht.destroy()
      process.exit(6)
    }
    dht.destroy()
  })
})

// Обработка ошибок DHT
dht.on('error', (err) => {
  clearTimeout(timeout)
  console.error('DHT error:', err.message || err)
  dht.destroy()
  process.exit(4)
})
