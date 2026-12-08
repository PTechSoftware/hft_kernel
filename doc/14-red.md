# 14 — Red

> **Prerrequisitos:** lecciones 04 (heap), 06 (reloj), 12 (PCI, MMIO, DMA, MSI-X);
> para la versión completa, 07–08 (scheduler, colas de espera), 11 (syscalls) y
> 13 (VFS y virtio común) · **Archivos que vas a tocar:** `src/drivers/net/`
> (nuevo: `virtio_net.rs`, `e1000.rs`), `src/net/` (nuevo: `ethernet.rs`,
> `arp.rs`, `ipv4.rs`, `icmp.rs`, `udp.rs`, `tcp/`, `socket.rs`), la shell
> ([shell.rs](../src/shell.rs)) · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Escribir un driver de placa de red sobre anillos de descriptores compartidos
  con el dispositivo, y razonar sobre propiedad de buffers y barreras de memoria.
- Parsear y construir tramas Ethernet, ARP, IPv4, ICMP, UDP y TCP leyendo los
  campos de la RFC, con el orden de bytes correcto.
- Calcular e incrementar el checksum de Internet, incluida la pseudo-cabecera.
- Implementar la máquina de estados de TCP, su retransmisión por tiempo y el
  control de flujo y de congestión básicos.
- Exponer todo a los procesos como sockets que son descriptores de archivo.
- Depurar con capturas de tráfico en Wireshark en lugar de adivinar.

## Lectura previa

1. **Fall & Stevens, *TCP/IP Illustrated, Volume 1*** (2ª ed., 2011): capítulos
   sobre *Link Layer*, *ARP*, *The Internet Protocol*, *ICMP*, *UDP* y la
   introducción a TCP (*TCP Connection Management*). Explica cada campo con
   capturas reales: leelo con Wireshark abierto.
2. **RFC 1071, *Computing the Internet Checksum*** (8 páginas). Lo vas a
   implementar en la primera hora y lo vas a usar en cuatro protocolos.
3. **VIRTIO spec v1.2**, sección *Network Device*, después de haber leído la
   parte de virtqueues en la lección 13.
4. **RFC 9293** (TCP), secciones 3.1 a 3.5 (formato de cabecera, terminología,
   números de secuencia, establecimiento y cierre). Recién cuando llegues a TCP.

## Teoría

### 1. Capas y encapsulado

| Capa | Protocolo | Qué resuelve | Identifica |
|---|---|---|---|
| Enlace | Ethernet | Tramas entre máquinas del mismo segmento | MAC (48 bits) |
| — | ARP | Averiguar la MAC que corresponde a una IP | — |
| Red | IPv4 | Direccionamiento y ruteo entre redes | IP (32 bits) |
| — | ICMP | Diagnóstico (`ping`) y errores | — |
| Transporte | UDP | Datagramas sin conexión ni garantías | Puerto (16 bits) |
| Transporte | TCP | Flujo confiable, ordenado, con control de congestión | Puerto (16 bits) |

Un `ping` viaja así:

```
┌──────────────┬────────────────┬──────────────┬──────────┐
│ Ethernet 14 B│ IPv4 20 B      │ ICMP 8 B     │ datos    │
│ type=0x0800  │ proto=1        │ type=8       │          │
└──────────────┴────────────────┴──────────────┴──────────┘
```

El kernel recibe la trama completa y la "pela" capa por capa: cada capa mira
un campo para decidir a quién le pasa el resto (*demultiplexado*).

### 2. Orden de bytes

Los protocolos de red son *big-endian* (el byte más significativo primero); x86
es *little-endian*. Cada campo de más de un byte se convierte al leer y al
escribir. En Rust no hagas *casts* de punteros a estructuras `#[repr(C)]` con
campos `u16`: además del orden, las tramas no garantizan alineación.

```rust
fn be16(b: &[u8], off: usize) -> u16 { u16::from_be_bytes([b[off], b[off + 1]]) }
fn put_be16(b: &mut [u8], off: usize, v: u16) { b[off..off + 2].copy_from_slice(&v.to_be_bytes()) }
```

Un patrón cómodo es un *view* sobre el slice con *getters* por campo
(`Ipv4Packet::new_checked(&buf)?.src()`), que es lo que hace `smoltcp`.

### 3. Formatos de cabecera

**Ethernet II** (sin el FCS, que agrega y verifica la placa):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 6 | MAC destino (`ff:ff:ff:ff:ff:ff` = broadcast) |
| 6 | 6 | MAC origen |
| 12 | 2 | EtherType: `0x0800` IPv4, `0x0806` ARP, `0x86DD` IPv6, `0x8100` VLAN |

Una trama mide como mínimo 64 bytes con FCS, es decir **60 sin él**: hay que
rellenar con ceros las más cortas. MTU típica: 1500 bytes de carga.

**ARP** sobre Ethernet/IPv4 (28 bytes):

| Offset | Tamaño | Campo | Valor |
|---|---|---|---|
| 0 | 2 | Tipo de hardware | 1 (Ethernet) |
| 2 | 2 | Tipo de protocolo | `0x0800` |
| 4 | 1 | Longitud de hardware | 6 |
| 5 | 1 | Longitud de protocolo | 4 |
| 6 | 2 | Operación | 1 pedido, 2 respuesta |
| 8 | 6 | MAC del emisor | |
| 14 | 4 | IP del emisor | |
| 18 | 6 | MAC del destinatario | ceros en un pedido |
| 24 | 4 | IP del destinatario | |

**IPv4** (20 bytes sin opciones):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 1 | Versión (4 bits altos, = 4) e IHL (4 bits bajos, en palabras de 32 bits; 5 = 20 bytes) |
| 1 | 1 | DSCP / ECN |
| 2 | 2 | Longitud total (cabecera + datos) |
| 4 | 2 | Identificación |
| 6 | 2 | Flags (bit `0x4000` DF, `0x2000` MF) y offset de fragmento (13 bits, en unidades de 8 bytes) |
| 8 | 1 | TTL |
| 9 | 1 | Protocolo: 1 ICMP, 6 TCP, 17 UDP |
| 10 | 2 | Checksum de la cabecera |
| 12 | 4 | IP origen |
| 16 | 4 | IP destino |

Un paquete es fragmento si `MF` está activo **o** el offset es distinto de 0.

**ICMP echo** (`ping`):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 1 | Tipo: 8 *echo request*, 0 *echo reply* |
| 1 | 1 | Código: 0 |
| 2 | 2 | Checksum (sobre todo el mensaje ICMP) |
| 4 | 2 | Identificador |
| 6 | 2 | Número de secuencia |
| 8 | … | Datos: la respuesta los devuelve idénticos |

**UDP** (8 bytes):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 2 | Puerto origen |
| 2 | 2 | Puerto destino |
| 4 | 2 | Longitud (cabecera + datos) |
| 6 | 2 | Checksum (en IPv4, 0 = "no calculado"; si el cálculo da 0 se envía `0xFFFF`) |

**TCP** (20 bytes sin opciones):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 2 | Puerto origen |
| 2 | 2 | Puerto destino |
| 4 | 4 | Número de secuencia |
| 8 | 4 | Número de confirmación (*ack*) |
| 12 | 1 | *Data offset* (4 bits altos, en palabras de 32 bits) |
| 13 | 1 | Flags: `CWR 0x80`, `ECE 0x40`, `URG 0x20`, `ACK 0x10`, `PSH 0x08`, `RST 0x04`, `SYN 0x02`, `FIN 0x01` |
| 14 | 2 | Ventana |
| 16 | 2 | Checksum |
| 18 | 2 | Puntero urgente |
| 20 | … | Opciones: MSS (tipo 2), escala de ventana (3), SACK permitido (4), timestamps (8) |

### 4. El checksum de Internet

Suma en complemento a uno de palabras de 16 bits, complementada al final
(RFC 1071). Propiedades útiles: no depende del orden de bytes de la máquina si
sumás y guardás de forma consistente, y verificar un paquete correcto (sumando
también el campo de checksum) da `0xFFFF` antes de complementar.

```rust
pub fn sum16(data: &[u8], mut acc: u32) -> u32 {
    let mut chunks = data.chunks_exact(2);
    for c in &mut chunks { acc += u16::from_be_bytes([c[0], c[1]]) as u32; }
    if let [last] = chunks.remainder() { acc += (*last as u32) << 8; } // byte impar: relleno a la derecha
    acc
}

pub fn finish(mut acc: u32) -> u16 {
    while acc >> 16 != 0 { acc = (acc & 0xFFFF) + (acc >> 16); }   // "end-around carry"
    !(acc as u16)
}
```

UDP y TCP suman además una **pseudo-cabecera** que no viaja: IP origen, IP
destino, un byte cero, el número de protocolo y la longitud del segmento
UDP/TCP. Así el checksum protege contra entregas a la IP equivocada.

```rust
fn pseudo(src: [u8; 4], dst: [u8; 4], proto: u8, len: u16) -> u32 {
    let mut acc = sum16(&src, 0);
    acc = sum16(&dst, acc);
    acc + proto as u32 + len as u32
}
// checksum_udp = finish(sum16(&segmento_con_checksum_en_cero, pseudo(...)))
```

Para modificar un campo de un paquete ya armado (por ejemplo bajar el TTL) no
hace falta recalcular todo: RFC 1624 da la fórmula incremental.

### 5. La placa de red: anillos de descriptores

Toda placa moderna (virtio-net, e1000, ixgbe) trabaja igual: el driver y la
placa comparten en RAM un anillo por dirección. Cada descriptor contiene la
**dirección física** de un buffer y su largo. La propiedad de cada descriptor
pasa de uno a otro:

```
   RX: el driver entrega buffers vacíos → la placa los llena por DMA → el driver los recoge
   TX: el driver entrega buffers llenos → la placa los envía → el driver los recupera

        driver escribe "tail"                 placa avanza "head"
               │                                      │
   ┌───┬───┬───▼───┬───┬───┬───┬───┬───┬───┬───┬──────▼┬───┐
   │ D │ D │ L │ L │ L │ L │ P │ P │ P │ D │ D │ D │ … │
   └───┴───┴───────┴───┴───┴───┴───┴───┴───┴───┴───────┴───┘
     D = del driver   L = libre para la placa   P = procesado, pendiente de recoger
```

**virtio-net** usa las virtqueues de la lección 13: cola 0 recepción, cola 1
transmisión (con una sola pareja). Particularidades:

- Cada paquete, en ambos sentidos, va precedido por una `virtio_net_hdr`:
  `flags: u8`, `gso_type: u8`, `hdr_len: u16`, `gso_size: u16`,
  `csum_start: u16`, `csum_offset: u16` y, en virtio 1.x (o con
  `VIRTIO_NET_F_MRG_RXBUF`), `num_buffers: u16`. Son **12 bytes** con
  `VIRTIO_F_VERSION_1`, 10 en legacy sin `MRG_RXBUF`. Para transmitir sin
  *offloads* basta con ponerla en cero.
- La MAC está en el espacio de configuración del dispositivo si se negocia
  `VIRTIO_NET_F_MAC` (bit 5).
- Los buffers de recepción deben poder contener cabecera + 1514 bytes (o más si
  negociás *offloads* grandes; no lo hagas al principio).

**Intel e1000** (8254x) emula hardware real; sus anillos son registros MMIO:

| Registro | Offset | Uso |
|---|---|---|
| `CTRL` | `0x0000` | Reset del dispositivo, *link up* |
| `STATUS` | `0x0008` | Estado del enlace |
| `ICR` / `IMS` | `0x00C0` / `0x00D0` | Causa y máscara de interrupciones |
| `RCTL` / `TCTL` | `0x0100` / `0x0400` | Habilitar recepción / transmisión |
| `RDBAL`, `RDBAH`, `RDLEN`, `RDH`, `RDT` | `0x2800`, `0x2804`, `0x2808`, `0x2810`, `0x2818` | Anillo de recepción |
| `TDBAL`, `TDBAH`, `TDLEN`, `TDH`, `TDT` | `0x3800`, `0x3804`, `0x3808`, `0x3810`, `0x3818` | Anillo de transmisión |
| `RAL0` / `RAH0` | `0x5400` / `0x5404` | Dirección MAC |

Descriptores *legacy* de 16 bytes: dirección del buffer (8), longitud (2), y
campos de estado; el bit `DD` (*descriptor done*, bit 0 del estado) indica que
la placa terminó. Antes de programar nada, verificá cada offset contra el
manual de Intel citado en la bibliografía.

**Barreras**: el driver debe escribir el contenido del descriptor, luego una
barrera de escritura, luego el índice (`avail.idx` o `TDT`). En x86 las
escrituras a memoria normal no se reordenan entre sí, pero **el compilador sí**
puede hacerlo: `fence(Release)` o `compiler_fence` más accesos volátiles. Para
leer un descriptor completado, leé primero el indicador (`used.idx` o `DD`), y
después, con barrera de lectura, el contenido.

### 6. Interrupciones, polling y *receive livelock*

Con interrupciones, cada paquete cuesta una entrada al kernel. A tasas altas el
sistema pasa todo el tiempo atendiendo interrupciones y nunca llega a procesar
los paquetes ya recibidos: **receive livelock** (Mogul y Ramakrishnan, 1997).
La solución general, que Linux llama NAPI:

1. Llega la interrupción: el handler la **deshabilita** en la placa y despierta
   a una tarea del kernel. Nada más.
2. La tarea procesa hasta un *presupuesto* de paquetes (por ejemplo 64)
   sondeando el anillo.
3. Si vació el anillo, rehabilita la interrupción y duerme. Si no, cede el CPU
   y vuelve a sondear.

Así, con poco tráfico hay baja latencia por interrupción; con mucho tráfico, el
costo por paquete baja porque se procesan en lotes. Detalle sutil: después de
rehabilitar la interrupción hay que volver a mirar el anillo una vez, porque
pudo llegar un paquete entre la última revisión y la rehabilitación.

### 7. ARP, ruteo y la decisión de envío

Para enviar un paquete IP:

```
si (dst & máscara) == (mi_ip & máscara) → siguiente salto = dst
si no                                   → siguiente salto = gateway
mac = cache_arp[siguiente salto]
  si existe → enviar
  si no     → encolar el paquete, enviar pedido ARP (broadcast), reintentar con timeout
```

La caché ARP tiene entradas con vencimiento (unos minutos). Al recibir un pedido
dirigido a tu IP, además de responder conviene aprender la MAC del emisor: casi
seguro vas a contestarle.

### 8. UDP y la tabla de sockets

UDP es casi solo demultiplexado: buscás el socket por `(ip_local, puerto_local)`
y encolás el datagrama con la dirección de origen. Si no existe, respondés ICMP
*port unreachable* (tipo 3, código 3), que es lo que hace que `nc -u` del otro
lado se entere.

### 9. TCP

TCP convierte un servicio de datagramas que pierde, duplica y desordena en un
flujo de bytes confiable. Tres mecanismos:

**Números de secuencia**: cada byte tiene un número de 32 bits; `SYN` y `FIN`
consumen uno cada uno. El *ack* indica el próximo byte que se espera. Las
comparaciones se hacen con aritmética modular:

```rust
fn seq_lt(a: u32, b: u32) -> bool { (a.wrapping_sub(b) as i32) < 0 }
```

El número inicial (ISN) debe ser impredecible (RFC 6528); un contador fijo es un
problema de seguridad conocido.

**Máquina de estados** (simplificada de RFC 9293):

```
                              ┌────────┐
               ┌──────────────│ CLOSED │──────────────┐
     listen()  │              └────────┘              │ connect() / enviar SYN
               ▼                                      ▼
          ┌────────┐  recibir SYN /           ┌──────────┐
          │ LISTEN │  enviar SYN+ACK          │ SYN-SENT │
          └────────┘ ──────────┐              └──────────┘
                               ▼                    │ recibir SYN+ACK / enviar ACK
                        ┌──────────┐                │
                        │ SYN-RCVD │ recibir ACK    │
                        └──────────┘ ─────┐         │
                                          ▼         ▼
                                      ┌─────────────────┐
                                      │   ESTABLISHED   │
                                      └─────────────────┘
                 close() / enviar FIN  │              │  recibir FIN / enviar ACK
                                       ▼              ▼
                               ┌────────────┐   ┌────────────┐
                               │ FIN-WAIT-1 │   │ CLOSE-WAIT │
                               └────────────┘   └────────────┘
                     recibir ACK │       │ recibir FIN    │ close() / enviar FIN
                                 ▼       ▼ / enviar ACK   ▼
                       ┌────────────┐ ┌─────────┐   ┌──────────┐
                       │ FIN-WAIT-2 │ │ CLOSING │   │ LAST-ACK │
                       └────────────┘ └─────────┘   └──────────┘
                  recibir FIN │            │ recibir ACK  │ recibir ACK
                  / enviar ACK▼            ▼              ▼
                           ┌───────────────────┐      ┌────────┐
                           │ TIME-WAIT (2·MSL) │ ───► │ CLOSED │
                           └───────────────────┘      └────────┘
```

Un `RST` válido lleva cualquier estado sincronizado a `CLOSED`. *Válido* quiere
decir con número de secuencia dentro de la ventana: aceptar cualquier `RST`
permite cortar conexiones ajenas.

**Ventanas, retransmisión y congestión**:

- **Ventana del receptor** (*flow control*): cuántos bytes puede aceptar el
  otro lado; con la opción de escala de ventana (RFC 7323) supera los 64 KiB.
- **Retransmisión por tiempo** (RFC 6298): se mantiene un RTT suavizado y su
  variación.

  ```
  primera medición R:  SRTT = R;  RTTVAR = R/2
  siguientes:          RTTVAR = 3/4·RTTVAR + 1/4·|SRTT − R|
                       SRTT   = 7/8·SRTT   + 1/8·R
  RTO = SRTT + max(G, 4·RTTVAR)     (mínimo recomendado 1 s; inicial 1 s)
  ```

  Al vencer el RTO se retransmite y se duplica el RTO (*backoff*). **Algoritmo
  de Karn**: no medir RTT sobre segmentos retransmitidos (no sabés a cuál
  transmisión corresponde el ack).
- **Control de congestión** (RFC 5681): una ventana de congestión `cwnd` limita
  lo enviado sin confirmar a `min(cwnd, ventana_receptor)`. *Slow start*: `cwnd`
  crece un MSS por ack (se duplica por RTT) hasta `ssthresh`; después
  *congestion avoidance*: crece un MSS por RTT. Tres acks duplicados →
  *fast retransmit* y `ssthresh = cwnd/2`. Vencimiento del RTO → `cwnd = 1 MSS`.
- **Detalles que muerden**: Nagle (agrupar segmentos chicos), *delayed ACK* y
  su interacción, *zero window probes* cuando el receptor anuncia ventana 0, y
  *TIME-WAIT* para no confundir segmentos viejos con una conexión nueva.

Por todo esto, la recomendación es escribir el stack propio hasta UDP y usar
`smoltcp` para TCP, o escribir un TCP propio como proyecto aparte con tests
exhaustivos en el host.

### 10. Sockets como archivos

Si el socket implementa el mismo trait que un archivo del VFS (lección 13),
`read`, `write`, `close` y `dup` funcionan sin código extra. Lo nuevo es que
`read` puede **bloquear** hasta que lleguen datos: el socket tiene una cola de
recepción y una `WaitQueue` (lección 08); la tarea de red encola y despierta.
Para atender muchas conexiones con una tarea, hace falta `poll`: cada objeto
expone "¿estás listo para leer/escribir?" y permite registrarse en su cola de espera.

## Práctica guiada

### Parte A — Driver

**Paso 1 — Elegir la primera placa: virtio-net.** Dispositivo paravirtualizado
con especificación pública y clara, el más simple de implementar y el más rápido
en máquinas virtuales. Reutiliza la infraestructura virtio de la lección 13. La
alternativa es el Intel e1000, que emula hardware real y está muy documentado.
Hacer uno bien y el otro después enseña qué partes del diseño eran generales.

**Paso 2 — Inicialización.** Reset, `ACKNOWLEDGE`, `DRIVER`, negociar
características (`VERSION_1` y `MAC`, nada más), `FEATURES_OK`, crear las colas 0
y 1, leer la MAC, `DRIVER_OK`. `disable-legacy=on` en QEMU fuerza la interfaz
moderna.

**Paso 3 — Recepción.** Preasigná N buffers (por ejemplo 256 de 2 KiB) de
memoria DMA y entregalos todos a la cola 0 como descriptores `WRITE`.

```rust
pub fn poll_rx(&mut self, mut deliver: impl FnMut(&[u8])) -> usize {
    let mut n = 0;
    while let Some((head, len)) = self.rxq.pop_used() {
        let buf = &self.rx_bufs[head as usize];
        let frame = &buf.as_slice()[NET_HDR_LEN..len as usize];   // saltear virtio_net_hdr
        deliver(frame);
        self.rxq.push_chain(&[buf.as_device_writable()]).unwrap(); // reponer el MISMO buffer
        n += 1;
    }
    if n > 0 { self.rxq.notify(); }
    n
}
```

Reponer el buffer en el mismo ciclo es lo que evita que la placa "se quede sin
lugar" después de unas pocas tramas.

**Paso 4 — Transmisión.** `send(frame)`: tomar un buffer libre del pool de TX,
copiar cabecera virtio en cero + trama (rellenada a 60 bytes), encolar,
notificar. Antes de cada envío, recuperar los buffers que el dispositivo ya
devolvió por el anillo *used*.

**Paso 5 — Trait `NetDevice`**, del que depende todo el stack:

```rust
pub trait NetDevice: Send {
    fn mac(&self) -> [u8; 6];
    fn mtu(&self) -> usize { 1500 }
    fn send(&mut self, frame: &[u8]) -> Result<(), NetError>;
    fn poll_rx(&mut self, deliver: &mut dyn FnMut(&[u8])) -> usize;
    fn link_up(&self) -> bool;
}
```

Un `LoopbackDevice` que implemente el mismo trait te permite probar el stack sin
placa.

**Paso 6 — Verificación mínima.** Imprimir en hexadecimal cada trama recibida.
Con la red de usuario de QEMU, lo primero que se ve es tráfico ARP y DHCP. Abrí
la captura en Wireshark en paralelo.

### Parte B — Protocolos

Dos caminos, combinables:

- **Usar `smoltcp`**: stack TCP/IP `no_std`. Se le implementa su trait de
  dispositivo (`phy::Device`) sobre tu `NetDevice` y funciona en poco tiempo.
  Sirve para validar el driver y para tener TCP sin escribirlo.
- **Escribirlo**: recomendado hasta UDP inclusive, porque es accesible y es donde
  más se aprende. TCP es un orden de magnitud más complejo.

Organizá el código de protocolos para que **no dependa del kernel**: funciones
que reciben `&[u8]` y devuelven resultados. Así corren como tests unitarios en
el host con `cargo test` normal.

**Paso 7 — Ethernet.** Parsear y construir la cabecera; despachar por
EtherType. Descartar tramas cuyo destino no sea tu MAC ni broadcast.

**Paso 8 — ARP.** Responder pedidos por tu IP; caché IP → MAC con vencimiento;
emitir pedidos y encolar el paquete que espera la respuesta (cola pequeña por
destino; si se llena, descartar).

**Paso 9 — IPv4.** Validar versión 4, `IHL >= 5`, longitud total ≤ largo
recibido, checksum; filtrar por destino; despachar por protocolo. Para enviar,
la decisión de ruteo de la sección 7. Rechazar fragmentos al principio.

**Paso 10 — ICMP.** Responder *echo request* copiando identificador, secuencia
y datos, con tipo 0 y checksum recalculado. En ese momento el kernel contesta
`ping`: primer hito visible. Agregá el comando `ping` a la shell, midiendo el
RTT con el reloj de la lección 06.

**Paso 11 — UDP.** Tabla de puertos abiertos, entrega a una cola por socket,
envío con checksum y pseudo-cabecera. Servidor de eco como prueba.

**Paso 12 — Configuración.** IP estática primero (`10.0.2.15/24`, gateway
`10.0.2.2` en la red de usuario de QEMU). Después un cliente DHCP (RFC 2131:
`DISCOVER` → `OFFER` → `REQUEST` → `ACK`, puertos 68 cliente y 67 servidor,
*magic cookie* `0x63825363` al inicio de las opciones) y un resolvedor DNS
básico (RFC 1035, consultas tipo A sobre UDP 53).

**Paso 13 — TCP**, por partes, con tests en el host en cada una:

1. Parseo y construcción de segmentos, checksum.
2. Máquina de estados: apertura en tres pasos, cierre, `RST`.
3. Números de secuencia y confirmaciones; ventana deslizante de envío y de recepción.
4. Retransmisión por tiempo con RFC 6298 y Karn.
5. Reordenamiento de segmentos fuera de orden (guardarlos hasta que llene el hueco).
6. Control de flujo (ventana del receptor) y de congestión (slow start, Reno).
7. Opciones: MSS primero; después escala de ventana, timestamps, SACK (RFC 2018).

Estructura sugerida del bloque de control de una conexión (TCB):

```rust
struct Tcb {
    state: State,
    local: SocketAddr, remote: SocketAddr,
    snd_una: u32, snd_nxt: u32, snd_wnd: u32, iss: u32,   // emisor
    rcv_nxt: u32, rcv_wnd: u32, irs: u32,                 // receptor
    cwnd: u32, ssthresh: u32,
    srtt: Option<Duration>, rttvar: Duration, rto: Duration,
    tx_buf: RingBuffer, rx_buf: RingBuffer,
    ooo: BTreeMap<u32, Vec<u8>>,                          // fuera de orden
    rx_wait: WaitQueue, tx_wait: WaitQueue,
}
```

**Paso 14 — API de sockets.** Syscalls `socket`, `bind`, `connect`, `listen`,
`accept`, `send`, `recv`, `close` (los mismos nombres que POSIX te dejan
portar programas). Un socket es un descriptor de archivo más. Las operaciones se
bloquean con las colas de espera de la lección 08.

**Paso 15 — Recepción por interrupciones al estilo NAPI.** El handler MSI-X de
la placa enmascara su interrupción y despierta a la tarea de red; la tarea hace
`poll_rx` con presupuesto, entrega a los protocolos, despierta a los procesos, y
rehabilita la interrupción cuando vacía el anillo (sección 6).

**Paso 16 — Esperar sobre varios descriptores.** `poll` (o `select`), necesario
para cualquier servidor que atienda más de una conexión.

## Configuración de QEMU

Red de usuario, sin privilegios. El invitado es `10.0.2.15`, el gateway
`10.0.2.2` y el DNS `10.0.2.3`:

```
-netdev user,id=n0,hostfwd=udp::5555-:5555,hostfwd=tcp::8080-:80
-device virtio-net-pci,netdev=n0,disable-legacy=on
-object filter-dump,id=d0,netdev=n0,file=red.pcap
```

- `hostfwd` redirige un puerto del host hacia el invitado. Es la única forma de
  iniciar conexiones desde afuera en este modo.
- `filter-dump` guarda todo el tráfico en un archivo que se abre con Wireshark.
  **Es la herramienta de depuración más importante de esta lección**: muestra
  exactamente qué bytes salieron y marca los checksums incorrectos (activá la
  validación de checksums en las preferencias de cada protocolo).
- En la red de usuario, el `ping` del invitado al gateway funciona; hacia
  Internet puede no funcionar, según la configuración del host.

Para pruebas realistas y mediciones, usar un dispositivo TAP con un puente
(`-netdev tap,...`): el invitado queda en la red del host como una máquina más y
se le puede hacer `ping` desde afuera.

## Cómo probarlo

- La captura muestra respuestas ARP bien formadas.
- `ping` desde el host (con TAP) o hacia `10.0.2.2` desde el kernel.
- Eco UDP: `nc -u localhost 5555` desde el host.
- Servidor TCP mínimo que responde un texto fijo: `curl localhost:8080`.
- Transferir varios megabytes por TCP y comparar un hash en ambos extremos.
- Tests unitarios de parseo y de checksum con paquetes capturados (exportá bytes
  desde Wireshark): corren en el host, sin QEMU.
- Pérdida simulada: un `NetDevice` envoltorio que descarta o reordena un
  porcentaje de tramas. TCP debe seguir entregando los datos íntegros.

## Errores típicos

- Orden de bytes: puertos, longitudes y direcciones invertidos.
- Checksum de UDP o TCP sin la pseudo-cabecera, o calculado con el campo de
  checksum sin poner en cero.
- Tramas de menos de 60 bytes sin relleno.
- virtio-net antepone una cabecera propia a cada paquete, en ambos sentidos;
  olvidarla, o usar 10 bytes en lugar de 12 con `VERSION_1`, desplaza todo.
- No reponer los buffers de recepción: la placa recibe unas cuantas tramas y se
  detiene.
- Barreras de memoria faltantes al publicar índices en los anillos compartidos.
- No responder ARP: desde afuera parece que "la red no anda", aunque IP esté bien.
- Comparar números de secuencia TCP con `<` en vez de aritmética modular: todo
  funciona hasta que la secuencia da la vuelta.
- Procesar protocolos dentro del handler de interrupción: latencias enormes y
  deadlocks con los locks de los sockets.
- Medir RTT sobre retransmisiones (sin Karn): el RTO se dispara o colapsa.

## Ejercicios

### Básicos

1. Comando `arp` en la shell que liste la caché con edad de cada entrada.
2. Contadores por capa (`rx_frames`, `rx_bad_checksum`, `rx_unknown_proto`,
   `tx_frames`) y un comando `netstat` que los muestre.
3. Respondé ICMP *port unreachable* a datagramas UDP sin socket, y verificalo
   con `nc -u` desde el host.

### Intermedios

1. Driver e1000 detrás del mismo trait `NetDevice`; el stack no debe cambiar.
2. Cliente DHCP completo, con renovación del *lease* usando los timers de la
   lección 06.
3. Reensamblado de fragmentos IPv4 con timeout y límite de memoria.
4. Medí el costo de recibir un paquete con interrupción vs. con polling usando
   el TSC, y graficá la latencia del eco UDP en ambos modos.

### Avanzados

1. TCP propio que pase una transferencia de 100 MiB con 1 % de pérdida simulada
   y compare el hash.
2. Implementá *fast retransmit* y *fast recovery* (Reno) y compará el tiempo de
   transferencia contra solo RTO bajo pérdida.
3. `poll` sobre sockets y un servidor HTTP mínimo que atienda varias conexiones
   desde un único proceso de usuario.

## Autoevaluación

1. ¿Por qué una trama Ethernet de 42 bytes (un pedido ARP) se envía como 60?
   <details><summary>Respuesta</summary>El mínimo de Ethernet es 64 bytes con
   FCS (60 sin él). Las más cortas se rellenan con ceros; algunas placas lo hacen
   solas, virtio no garantiza que el otro extremo lo haga.</details>
2. Recibís un paquete IPv4 cuyo primer byte es `0x46`. ¿Dónde empieza la carga?
   <details><summary>Respuesta</summary>IHL = 6 palabras de 32 bits = 24 bytes:
   hay 4 bytes de opciones. La carga empieza en el byte 24 de la cabecera
   IP.</details>
3. ¿Qué protege la pseudo-cabecera del checksum UDP/TCP?
   <details><summary>Respuesta</summary>Que un segmento correcto se entregue a la
   dirección o protocolo equivocados (por ejemplo, por una cabecera IP corrupta
   que pasó su propio checksum). Liga el segmento a sus IPs, protocolo y
   largo.</details>
4. ¿Qué es *receive livelock* y cómo lo evita NAPI?
   <details><summary>Respuesta</summary>A alta tasa, el CPU dedica todo el tiempo
   a entrar y salir de interrupciones de recepción y nunca procesa los paquetes,
   así que el rendimiento útil cae a cero. NAPI deshabilita la interrupción al
   primer aviso y procesa por sondeo con presupuesto hasta vaciar el
   anillo.</details>
5. `snd_una = 0xFFFF_FF00` y llega un ack `0x0000_0010`. ¿Es nuevo?
   <details><summary>Respuesta</summary>Sí: `0x10.wrapping_sub(0xFFFFFF00) =
   0x110`, positivo como `i32`, así que el ack está 272 bytes por delante. Con
   `<` sin módulo lo descartarías.</details>
6. ¿Por qué no se mide RTT sobre un segmento retransmitido?
   <details><summary>Respuesta</summary>El ack no dice a cuál de las
   transmisiones responde; tomar la medición puede subestimar o sobreestimar
   el RTT (ambigüedad de retransmisión, resuelta por el algoritmo de
   Karn).</details>
7. ¿Para qué sirve el estado TIME-WAIT?
   <details><summary>Respuesta</summary>Para poder retransmitir el último ACK si
   se perdió, y para que segmentos retrasados de la conexión vieja no se
   confundan con una nueva con los mismos puertos: se espera 2·MSL.</details>
8. En el driver, ¿por qué el buffer recibido se repone en la cola en el mismo
   ciclo de `poll_rx`?
   <details><summary>Respuesta</summary>Porque la placa solo puede escribir en
   buffers que le entregaste; si no se reponen, el anillo se vacía y la placa
   descarta todo lo que llega después.</details>

## Listo cuando

- [ ] El kernel responde `ping`.
- [ ] Hay un eco UDP funcionando.
- [ ] Hay TCP (propio o con `smoltcp`) capaz de transferir datos sin errores.
- [ ] Un programa de usuario abre un socket y atiende conexiones.

## Bibliografía

### Esencial

- **Fall & Stevens, *TCP/IP Illustrated, Volume 1: The Protocols*** (2ª ed.,
  Addison-Wesley, 2011), capítulos de enlace, ARP, IP, ICMP, UDP y los de TCP. —
  La explicación de referencia de cada protocolo, con trazas reales.
- **RFCs del camino mínimo**: 826 (ARP), 791 (IPv4), 792 (ICMP), 768 (UDP),
  1071 (checksum), 9293 (TCP; reemplaza a 793). — La fuente normativa; cortas y
  legibles salvo TCP.
- **OASIS, *Virtual I/O Device (VIRTIO) Version 1.2***, sección *Network Device*.
  — Cabecera, colas y *features* de virtio-net.
- **RFC 1122, *Requirements for Internet Hosts — Communication Layers***. — Qué
  *debe* hacer un host (ARP, IP, ICMP, TCP) más allá de los formatos; una lista
  de control para tu stack.

### Complementaria

- **Wright & Stevens, *TCP/IP Illustrated, Volume 2: The Implementation***
  (Addison-Wesley, 1995). — El stack de BSD comentado línea por línea: la mejor
  guía para escribir el tuyo, sobre todo TCP.
- **Stevens, Fenner & Rudoff, *UNIX Network Programming, Volume 1: The Sockets
  Networking API*** (3ª ed., 2003). — La API de sockets desde el lado del
  usuario: qué semántica tiene que ofrecer tu kernel.
- **RFCs de TCP avanzado**: 6298 (RTO), 5681 (congestión), 7323 (escala de
  ventana y timestamps), 2018 (SACK), 6528 (ISN), 1624 (checksum incremental);
  y de configuración: 2131 (DHCP), 1035 (DNS).
- **Intel, *PCI/PCI-X Family of Gigabit Ethernet Controllers Software
  Developer's Manual*** (8254x). — Registros y descriptores del e1000.
- **Corbet, Rubini & Kroah-Hartman, *Linux Device Drivers*** (3ª ed., 2005,
  gratis), capítulo *Network Drivers*. — Cómo se estructura un driver de red
  en Linux (algo desactualizado en NAPI, pero claro).

### Papers y artículos

- **Jacobson, "Congestion Avoidance and Control"**, SIGCOMM 1988. — De dónde
  salen slow start, la estimación de RTO y el control de congestión.
- **Mogul & Ramakrishnan, "Eliminating Receive Livelock in an Interrupt-Driven
  Kernel"**, ACM TOCS, 1997. — El problema y la solución que inspiran NAPI.
- **Emmerich et al., "The Case for Writing Network Drivers in High-Level
  Programming Languages"**, ANCS 2019. — El proyecto ixy: drivers de red en
  varios lenguajes, incluido Rust, escritos para ser leídos.
- **Rizzo, "netmap: A Novel Framework for Fast Packet I/O"**, USENIX ATC 2012. —
  Anillos compartidos con el usuario y procesamiento por lotes; anticipa la
  lección 15.

### Código para leer

- **smoltcp** (Rust, `no_std`): stack completo, muy legible; mirá `wire/` para
  parseo de cabeceras y `socket/tcp.rs` para la máquina de estados.
- **ixy.rs** y **ixy** (C): drivers ixgbe y virtio en modo polling, en pocos
  cientos de líneas.
- **Crate `virtio-drivers`**: implementación de virtio-net `no_std`.
- **lwIP** (C): stack TCP/IP para sistemas embebidos, alternativa a smoltcp para
  comparar.
- **Labs de MIT 6.1810 (xv6)**: el lab *networking* pide completar un driver
  e1000 para xv6; su enunciado es una buena guía paso a paso.

Bibliografía general del curso: [recursos.md](recursos.md). Conceptos de base:
[00-fundamentos.md](00-fundamentos.md).
