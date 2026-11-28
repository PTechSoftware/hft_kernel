# 14 — Red

## Objetivo

Enviar y recibir paquetes: un driver de placa de red y, encima, los protocolos
hasta UDP y TCP, expuestos a los programas mediante sockets.

## Requisitos previos

Imprescindibles: heap (04), PCI y DMA (12), reloj (06). El scheduler (07) **no**
es imprescindible para empezar: un stack de red puede funcionar por sondeo
(*polling*) desde el bucle principal. Para la versión definitiva sí hacen falta
el scheduler y la sincronización (07 y 08), porque los procesos se bloquean
esperando datos, y el VFS (13) si los sockets van a ser descriptores de archivo.

## Conceptos

- **Capas**:

| Capa | Protocolo | Qué resuelve |
|---|---|---|
| Enlace | Ethernet | Tramas entre máquinas del mismo segmento, por dirección MAC |
| — | ARP | Averiguar la MAC que corresponde a una IP |
| Red | IPv4 | Direccionamiento y ruteo entre redes |
| — | ICMP | Diagnóstico (`ping`) y errores |
| Transporte | UDP | Datagramas sin conexión ni garantías |
| Transporte | TCP | Flujo confiable, ordenado, con control de congestión |

- **Orden de bytes**: los protocolos de red son *big-endian*; x86 es
  *little-endian*. Cada campo de más de un byte se convierte.
- **Anillos de descriptores**: el driver y la placa comparten dos colas
  circulares (recepción y transmisión). Cada descriptor apunta a un buffer por su
  dirección física. La placa llena los buffers de recepción por DMA y avisa.
- **Interrupciones vs. polling**: con interrupciones, el kernel se entera cuando
  llega un paquete, pagando el costo de la interrupción. Con polling, un bucle
  consulta el anillo continuamente: usa un núcleo al 100 %, pero la latencia es
  mínima. Para uso general, lo habitual es interrupciones, pasando a sondeo
  temporalmente cuando hay mucho tráfico (lo que Linux llama NAPI).
- **Checksum de Internet**: suma en complemento a uno de palabras de 16 bits,
  usada por IPv4, ICMP, UDP y TCP. Los dos últimos incluyen una pseudo-cabecera.

## Pasos

### Parte A — Driver

1. **Elegir la primera placa: virtio-net.** Es un dispositivo paravirtualizado
   con especificación pública y clara, el más simple de implementar y el más
   rápido en máquinas virtuales. La alternativa es el Intel e1000, que emula
   hardware real y está muy documentado. Hacer uno bien y el otro después enseña
   qué partes del diseño eran generales.

2. **Inicialización de virtio**: reset, negociación de características, creación
   de las *virtqueues* (recepción y transmisión), lectura de la MAC, y marca de
   driver listo. Usar el modo *legacy* o el moderno según lo que resulte más
   claro; `disable-legacy=on` en QEMU fuerza el moderno.

3. **Recepción**: llenar la cola de recepción con buffers preasignados.
   Implementar `poll_rx()`, que recoge los paquetes completados y repone buffers.

4. **Transmisión**: `send(trama)` que coloca el buffer en la cola y notifica al
   dispositivo; recuperar los buffers ya enviados.

5. **Trait `NetDevice`**: `mac()`, `send()`, `poll_rx()`, estado del enlace. El
   stack depende solo de este trait.

6. **Verificación mínima**: imprimir en hexadecimal cada trama recibida. Con la
   red de usuario de QEMU, lo primero que se ve es tráfico ARP y DHCP.

### Parte B — Protocolos

Dos caminos, que se pueden combinar:

- **Usar `smoltcp`**: stack TCP/IP en Rust para `no_std`. Se le implementa un
  trait de dispositivo sobre tu `NetDevice` y queda funcionando en poco tiempo.
  Sirve para validar el driver y para tener TCP sin escribirlo.
- **Escribirlo**: recomendado hasta UDP inclusive, porque es accesible y es donde
  más se aprende. TCP es un orden de magnitud más complejo.

Orden para la implementación propia:

7. **Ethernet**: parsear y construir la cabecera (MAC destino, MAC origen, tipo).
   Despachar por tipo: `0x0806` ARP, `0x0800` IPv4.

8. **ARP**: responder pedidos por la IP propia; tabla de caché IP → MAC; emitir
   pedidos y encolar el paquete que espera la respuesta.

9. **IPv4**: validar versión, longitud y checksum; filtrar por destino; despachar
   por protocolo. Para enviar: decidir si el destino está en la red local o va al
   gateway. Dejar la fragmentación para más adelante: rechazar los fragmentos.

10. **ICMP**: responder al *echo request*. En ese momento el kernel contesta
    `ping`, que es el primer hito visible. Agregar el comando `ping` a la shell.

11. **UDP**: tabla de puertos abiertos, entrega a una cola por socket, envío.
    Servidor de eco como prueba.

12. **Configuración**: IP estática primero. Después un cliente DHCP (corre sobre
    UDP) y un resolvedor DNS básico.

13. **TCP**, por partes:
    - Máquina de estados: apertura en tres pasos, cierre, `RST`.
    - Números de secuencia y confirmaciones; ventana deslizante.
    - Retransmisión por tiempo, con estimación del tiempo de ida y vuelta.
    - Reordenamiento de segmentos fuera de orden.
    - Control de flujo (ventana del receptor) y de congestión (arranque lento,
      Reno o CUBIC).
    - Opciones: MSS, escala de ventana, timestamps, SACK.

14. **API de sockets**: syscalls `socket`, `bind`, `connect`, `listen`,
    `accept`, `send`, `recv` y `close`. Un socket es un descriptor de archivo
    más, de modo que `read` y `write` también funcionan sobre él. Las
    operaciones se bloquean usando las colas de espera de la etapa 08.

15. **Recepción por interrupciones**: el handler de la placa despierta a una
    tarea del kernel que procesa los paquetes y despierta, a su vez, a los
    procesos que esperaban datos. El handler en sí hace lo mínimo.

16. **Esperar sobre varios descriptores**: `poll` o `select`, necesario para
    cualquier servidor que atienda más de una conexión.

## Configuración de QEMU

Red de usuario, sin privilegios. El invitado es `10.0.2.15`, el gateway
`10.0.2.2` y el DNS `10.0.2.3`:

```
-netdev user,id=n0,hostfwd=udp::5555-:5555,hostfwd=tcp::8080-:80
-device virtio-net-pci,netdev=n0
-object filter-dump,id=d0,netdev=n0,file=red.pcap
```

- `hostfwd` redirige un puerto del host hacia el invitado. Es la única forma de
  iniciar conexiones desde afuera en este modo.
- `filter-dump` guarda todo el tráfico en un archivo que se abre con Wireshark.
  **Es la herramienta de depuración más importante de esta etapa**: muestra
  exactamente qué bytes salieron y marca los checksums incorrectos.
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
- Tests unitarios de parseo y de checksum con paquetes capturados: se pueden
  correr en el host, sin QEMU, si esa parte del código no depende del kernel.

## Errores típicos

- Orden de bytes: puertos, longitudes y direcciones invertidos.
- Checksum de UDP o TCP sin la pseudo-cabecera, o calculado con el campo de
  checksum sin poner en cero.
- Tramas de menos de 60 bytes sin relleno.
- virtio-net antepone una cabecera propia a cada paquete, en ambos sentidos;
  olvidarla desplaza todo.
- No reponer los buffers de recepción: la placa recibe unas cuantas tramas y se
  detiene.
- Barreras de memoria faltantes al publicar índices en los anillos compartidos.
- No responder ARP: desde afuera parece que "la red no anda", aunque IP esté bien.

## Listo cuando

- [ ] El kernel responde `ping`.
- [ ] Hay un eco UDP funcionando.
- [ ] Hay TCP (propio o con `smoltcp`) capaz de transferir datos sin errores.
- [ ] Un programa de usuario abre un socket y atiende conexiones.
