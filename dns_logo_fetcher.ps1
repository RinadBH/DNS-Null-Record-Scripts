# DNS Image Retrieval Script
# This script retrieves binary data (image) over DNS protocol by querying a specific domain
# The data is embedded in DNS TXT records and reconstructed into an image file

# Configuration
# =============================================================================
# Define the output path for the retrieved image
$imagePath = "$env:USERPROFILE\Desktop\logo.png"

# DNS Query Setup
# =============================================================================
# Establish TCP connection to DNS server (1.1.1.1 on port 53)
$tcpClient = New-Object System.Net.Sockets.TcpClient("1.1.1.1", 53)
$networkStream = $tcpClient.GetStream()

# Build DNS Query Packet
# =============================================================================
# DNS query header (standard DNS query format)
# Bytes: Transaction ID (0,1), Flags (1,0), Questions (0,1), Answers (0,0), 
#        Authority RRs (0,0), Additional RRs (0,0)
$queryBytes = [byte[]](0, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0)

# Parse the domain name and encode it in DNS format
# Each label is prefixed with its length
$domainName = "full-chunk-data.null.dns.rbsec.blog"
$domainName.Split('.') | ForEach-Object {
    # Add length of the label
    $queryBytes += [byte]$_.Length
    # Add the label itself in ASCII encoding
    $queryBytes += [Text.Encoding]::ASCII.GetBytes($_)
}

# Append DNS query footer
# Query type (0,10 = NULL record) and class (0,1 = IN/Internet)
$queryBytes += [byte[]](0, 0, 10, 0, 1)

# Send DNS Query
# =============================================================================
# Prepend the query length in network byte order (big-endian)
$lengthBytes = [BitConverter]::GetBytes([int16]$queryBytes.Length)
[Array]::Reverse($lengthBytes)

# Send the length-prefixed query over TCP
$networkStream.Write($lengthBytes + $queryBytes, 0, $queryBytes.Length + 2)
$networkStream.Flush()

# Receive DNS Response
# =============================================================================
# Read the 2-byte response length header
$lengthBuffer = New-Object byte[] 2
$networkStream.Read($lengthBuffer, 0, 2) | Out-Null

# Convert length from network byte order to host byte order
[Array]::Reverse($lengthBuffer)
$responseLength = [BitConverter]::ToInt16($lengthBuffer, 0)

# Read the complete DNS response
$responseBytes = New-Object byte[] $responseLength
$totalBytesRead = 0
while ($totalBytesRead -lt $responseLength) {
    $bytesRead = $networkStream.Read($responseBytes, $totalBytesRead, $responseLength - $totalBytesRead)
    $totalBytesRead += $bytesRead
}

# Close the TCP connection
$tcpClient.Close()

# Parse DNS Response and Extract Image Data
# =============================================================================
# Skip DNS header (12 bytes)
$offset = 12

# Skip the query section (find the null terminator)
while ($responseBytes[$offset]) {
    $offset++
}

# Skip query type and class (5 bytes total: 1 null terminator + 2 type + 2 class)
$offset += 5

# Skip the answer name (compressed or full domain name)
while ($responseBytes[$offset]) {
    # Check for DNS name compression (pointer indicated by bits 11 being set)
    if ($responseBytes[$offset] -ge 192) {
        # Compressed name: skip 2 bytes (pointer)
        $offset += 2
        break
    }
    $offset++
}

# Skip answer type, class, and TTL (10 bytes total: 2 type + 2 class + 4 TTL + 2 data length)
$offset += 10

# Extract the data length from the RDATA length field
# Read 2 bytes in reverse order (network byte order)
$dataLength = [BitConverter]::ToUInt16($responseBytes[($offset - 1)..($offset - 2)], 0)

# Extract and Save Image Data
# =============================================================================
# Extract the image bytes from the DNS response
$imageData = $responseBytes[$offset..($offset + $dataLength - 1)]

# Write the image data to the specified file path
[IO.File]::WriteAllBytes("$imagePath", $imageData)
