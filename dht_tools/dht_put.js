const DHT = require('bittorrent-dht')
const bencode = require('bencode')
const nacl = require('tweetnacl')
const crypto = require('crypto')

const seed = Buffer.from(crypto.createHash('sha256').update('DecenTubeDemoIndexerKey').digest())
const kp = nacl.sign.keyPair.fromSeed(seed)
const pub = Buffer.from(kp.publicKey)
const secret = Buffer.from(kp.secretKey)

function sign (buf) {
  const sig = nacl.sign.detached(new Uint8Array(buf), new Uint8Array(secret))
  return Buffer.from(sig)
}

if (process.argv.length < 4) {
  console.log('usage: node dht_put.js "<author>" \'<json>\'')
  process.exit(1)
}

const author = process.argv[2]
const valueObj = JSON.parse(process.argv[3])
const value = bencode.encode(valueObj)
const salt = Buffer.from(`author:${author}`, 'utf8')

const dht = new DHT()

// Улучшенная обработка ошибок и таймаутов
const timeout = setTimeout(() => {
  console.error('DHT PUT timeout after 25 seconds')
  dht.destroy()
  process.exit(3)
}, 25000)

dht.listen(() => {
  const opts = { k: pub, seq: Date.now(), v: value, salt, sign }
  dht.put(opts, (err, hash) => {
    clearTimeout(timeout)
    if (err) {
      console.error('PUT error:', err.message || err)
      dht.destroy()
      process.exit(2)
    }
    console.log(JSON.stringify({ 
      ok: true, 
      key: hash.toString('hex'), 
      pubkey: pub.toString('hex'),
      timestamp: Date.now()
    }, null, 2))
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
