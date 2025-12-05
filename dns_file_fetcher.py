#!/usr/bin/env python3
"""
DNS File Fetcher
Reconstructs files by fetching data from DNS NULL records.
"""

import argparse
import subprocess
import sys
import os
import re
from pathlib import Path


class Colors:
    """ANSI color codes for terminal output."""
    RED = '\033[0;31m'
    GREEN = '\033[0;32m'
    YELLOW = '\033[1;33m'
    NC = '\033[0m'  # No Color


def print_colored(message, color=Colors.NC):
    """Print a colored message to the terminal."""
    print(f"{color}{message}{Colors.NC}")


def print_error(message):
    """Print an error message in red."""
    print_colored(f"Error: {message}", Colors.RED)


def print_success(message):
    """Print a success message in green."""
    print_colored(f"✓ {message}", Colors.GREEN)


def print_info(message):
    """Print an info message in yellow."""
    print_colored(message, Colors.YELLOW)


def run_dig_command(query, record_type="TXT"):
    """
    Execute a dig command and return the output.
    
    Args:
        query: The DNS query to perform
        record_type: The DNS record type (TXT or NULL)
    
    Returns:
        The dig command output as a string, or None if failed
    """
    try:
        result = subprocess.run(
            ["dig", "+short", query, record_type],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode != 0:
            return None
            
        return result.stdout.strip()
    
    except subprocess.TimeoutExpired:
        print_error(f"DNS query timed out for {query}")
        return None
    except FileNotFoundError:
        print_error("'dig' command not found. Please install dnsutils/bind-tools package.")
        sys.exit(1)
    except Exception as e:
        print_error(f"Failed to execute dig command: {e}")
        return None


def fetch_metadata(base, zone):
    """
    Fetch metadata from DNS TXT record to determine the number of chunks.
    
    Args:
        base: The base name for DNS records
        zone: The DNS zone to query
    
    Returns:
        Number of chunks as an integer
    """
    print_info("[1/3] Fetching metadata...")
    
    query = f"meta.{base}.{zone}"
    meta = run_dig_command(query, "TXT")
    
    if not meta:
        print_error(f"Failed to fetch metadata from {query}")
        print("Make sure the DNS server is running and the record exists.")
        sys.exit(1)
    
    # Remove quotes from TXT record
    meta = meta.replace('"', '')
    
    print(f"Metadata: {meta}")
    
    # Validate that metadata is a number
    if not re.match(r'^\d+$', meta):
        print_error("Invalid chunk count in metadata")
        print(f"Expected a number, got: {meta}")
        sys.exit(1)
    
    chunks = int(meta)
    print_success(f"Found {chunks} chunks to fetch")
    print()
    
    return chunks


def fetch_chunk(chunk_id, base, zone):
    """
    Fetch a single chunk from DNS NULL record.
    
    Args:
        chunk_id: The chunk number to fetch
        base: The base name for DNS records
        zone: The DNS zone to query
    
    Returns:
        Bytes data of the chunk, or None if failed
    """
    query = f"{base}{chunk_id}.{zone}"
    dig_output = run_dig_command(query, "NULL")
    
    if not dig_output:
        return None
    
    # Extract hex data - remove "\# <number> " prefix and all whitespace
    # The NULL record format is: \# <length> <hex_data>
    hex_data = re.sub(r'\\#\s+\d+\s+', '', dig_output)
    hex_data = re.sub(r'\s+', '', hex_data)
    
    if not hex_data:
        return None
    
    # Validate hex string
    if not re.match(r'^[0-9a-fA-F]+$', hex_data):
        print_error(f"Invalid hex data for chunk {chunk_id}")
        return None
    
    # Convert hex to bytes
    try:
        return bytes.fromhex(hex_data)
    except ValueError as e:
        print_error(f"Failed to convert hex to bytes for chunk {chunk_id}: {e}")
        return None


def fetch_all_chunks(chunks, base, zone):
    """
    Fetch all chunks from DNS.
    
    Args:
        chunks: Total number of chunks to fetch
        base: The base name for DNS records
        zone: The DNS zone to query
    
    Returns:
        List of byte data for each chunk
    """
    print_info(f"[2/3] Fetching {chunks} chunks...")
    
    chunk_data = []
    failed = 0
    
    for i in range(chunks):
        print(f"  Chunk {i + 1}/{chunks}... ", end='', flush=True)
        
        data = fetch_chunk(i, base, zone)
        
        if data is None:
            print_colored("FAILED (no response or invalid data)", Colors.RED)
            failed += 1
            chunk_data.append(b'')  # Placeholder for failed chunk
            continue
        
        chunk_data.append(data)
        print_colored(f"OK ({len(data)} bytes)", Colors.GREEN)
    
    print()
    
    if failed > 0:
        print_error(f"Failed to fetch {failed} chunk(s)")
        sys.exit(1)
    
    return chunk_data


def reconstruct_file(chunk_data, output_file):
    """
    Reconstruct the file from chunks and write to disk.
    
    Args:
        chunk_data: List of byte data for each chunk
        output_file: Path to the output file
    """
    print_info("[3/3] Reconstructing file...")
    
    try:
        # Create output directory if it doesn't exist
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Write all chunks to file
        with open(output_file, 'wb') as f:
            for chunk in chunk_data:
                f.write(chunk)
        
        # Get file size
        file_size = os.path.getsize(output_file)
        
        print_success("Success!")
        print()
        print("=" * 40)
        print(f"Output file: {output_file}")
        print(f"File size: {file_size} bytes")
        print("=" * 40)
        
        # Try to identify file type using 'file' command
        try:
            result = subprocess.run(
                ["file", output_file],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                print()
                print(result.stdout.strip())
        except (FileNotFoundError, subprocess.TimeoutExpired):
            # 'file' command not available or timed out, skip file type detection
            pass
    
    except IOError as e:
        print_error(f"Failed to write output file: {e}")
        sys.exit(1)
    except Exception as e:
        print_error(f"Unexpected error during file reconstruction: {e}")
        sys.exit(1)


def main():
    """Main function to orchestrate the DNS file fetching process."""
    parser = argparse.ArgumentParser(
        description="Fetch and reconstruct files from DNS NULL records",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s -o image.jpg -b chunk -z null.dns.example.com
  %(prog)s --output document.pdf --base data --zone files.dns.example.org
        """
    )
    
    parser.add_argument(
        '-o', '--output',
        required=True,
        help='Output file path'
    )
    
    parser.add_argument(
        '-b', '--base',
        required=True,
        help='Base name for DNS records (e.g., "chunk")'
    )
    
    parser.add_argument(
        '-z', '--zone',
        required=True,
        help='DNS zone to query (e.g., "null.dns.example.com")'
    )
    
    args = parser.parse_args()
    
    # Print header
    print_colored("DNS File Fetcher", Colors.GREEN)
    print("=" * 40)
    print(f"Zone: {args.zone}")
    print(f"Base name: {args.base}")
    print(f"Output: {args.output}")
    print()
    
    # Step 1: Fetch metadata
    chunks = fetch_metadata(args.base, args.zone)
    
    # Step 2: Fetch all chunks
    chunk_data = fetch_all_chunks(chunks, args.base, args.zone)
    
    # Step 3: Reconstruct file
    reconstruct_file(chunk_data, args.output)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
        print_error("Operation cancelled by user")
        sys.exit(130)
    except Exception as e:
        print_error(f"Unexpected error: {e}")
        sys.exit(1)