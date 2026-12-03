import ipaddress
import logging
import re
import time
from copy import deepcopy

from network_puzzles import device, session
from network_puzzles.core import ItemBase, conform_json_values, get_puzzle_distance
from network_puzzles.interface import BROADCAST_MAC, GENERIC_IP4, IpAddress
from network_puzzles.link import Link
from network_puzzles.nic import Nic

logger = logging.getLogger(__name__)

PACKET_TYPES = (
    "dhcp",
    "dhcp-request",
    "dhcp-response",
    "ping",
    "ping-response",
    "traceroute-request",
    "traceroute-response",
    "tunnel",
)


class Packet(ItemBase):

    def __init__(self, json_data=None):
        EMPTY_PACKET_JSON = {
            "packettype": "",
            "VLANID": 0,  # start on the default vlan
            "health": 100,  # health.  This will drop as the packet goes too close to things causing interferance
            "sourceIP": "",
            "TTL": 32,  # The initial time-to-live.  This is really only needed for traceroute packets
            "sourceMAC": "",
            "destIP": "",
            "destMAC": "",
            "tdestIP": "",  # If we are going through a router.  Mainly so we know which interface we are supposed to be using
            "status": "good",
            "statusmessage": "",
            "payload": "",
            "justcreated": True,
            "key": "",  # encryption key; used for VPNs
            "packetlocation": "",  # where the packet is.  Should almost always be a link name
            "packetDirection": 0,  # Which direction are we going on a network link.  1=src to dest, 2=dest to src
            "packetDistance": 0,  # The % distance the packet has traversed.  This is incremented until it reaches 100%
        }
        if json_data is None:
            # deepcopy keeps class attribute from being changed.
            json_data = deepcopy(EMPTY_PACKET_JSON)
            # Seconds since epoc. Failsafe that will kill the packet if too much time has passed
            json_data["starttime"] = int(time.time() * 1000)
        super().__init__(json_data)
        self.session = session
        # TODO: Consider adding packet data to puzzle JSON for comprehensive tracking.
        # If this is done, then json_data should be copied before instantiating
        # this class rather than being copied here.
        # if self.session.puzzle:
        #     self.session.puzzle.add_packet(self.json)
        self.damage_count = 0
        self.health_init = self.health

    @property
    def destination_ip(self):
        return self.json.get("destIP")

    @destination_ip.setter
    def destination_ip(self, value):
        self.json["destIP"] = value

    @property
    def destination_mac(self):
        return self.json.get("destMAC")

    @destination_mac.setter
    def destination_mac(self, value):
        self.json["destMAC"] = value

    @property
    def direction(self) -> int | None:
        """1 if packet travels in same direction as link hostname; 2 if it's reversed"""
        return self.json.get("packetDirection")

    @direction.setter
    def direction(self, value):
        value = int(value)  # ensure int
        self.json["packetDirection"] = value

    @property
    def distance(self):
        return self.json.get("packetDistance")

    @distance.setter
    def distance(self, value):
        self.json["packetDistance"] = value

    @property
    def hash_id(self):
        """Get unique identifier by hashing specific properties of packet data."""
        # NOTE: When a packet is passed through and back out a device the new
        # one is made from a copy of the old one. This requires that the hash_id
        # get calculated on the fly rather than stored.
        return hash(
            (
                self.source_ip,
                self.source_mac,
                self.destination_ip,
                self.destination_mac,
                self.packet_location,
            )
        )

    @property
    def health(self):
        return self.json.get("health")

    @health.setter
    def health(self, value):
        self.json["health"] = value

    @property
    def in_host(self):
        if "inhost" not in self.json:
            self.json["inhost"] = ""
        return self.json.get("inhost")

    @in_host.setter
    def in_host(self, value):
        value = str(value)
        self.json["inhost"] = value

    @property
    def in_interface(self):
        if "ininterface" not in self.json:
            self.json["ininterface"] = ""
        return self.json.get("ininterface")

    @in_interface.setter
    def in_interface(self, value):
        value = str(value)
        self.json["ininterface"] = value

    @property
    def packet_location(self):
        return self.json.get("packetlocation", "")

    @packet_location.setter
    def packet_location(self, value):
        self.json["packetlocation"] = value

    @property
    def packettype(self):
        return self.json.get("packettype", "").lower()

    @packettype.setter
    def packettype(self, value):
        if not isinstance(value, str):
            raise TypeError(f"Invalid type for `packettype`: {type(value)}")
        elif value.lower() not in PACKET_TYPES:
            raise ValueError(f"Invalid value for `packettype`: {value}")
        self.json["packettype"] = value.lower()

    @property
    def key(self):
        return self.json.get("key")

    @key.setter
    def key(self, value):
        if not isinstance(value, str):
            raise TypeError(f"Invalid type for `key`: {type(value)}")
        self.json["key"] = value

    @property
    def justcreated(self):
        return self.json.get("justcreated")

    @justcreated.setter
    def justcreated(self, value):
        if not isinstance(value, bool):
            raise TypeError(f"Invalid type for `justcreated`: {type(value)}")
        self.json["justcreated"] = value

    @property
    def path(self):
        conform_json_values(self.json, "path")
        return self.json.get("path")

    @property
    def payload(self):
        return self.json.get("payload")

    @payload.setter
    def payload(self, value):
        # the payload will often be a packet, or a dict
        if (
            not isinstance(value, dict)
            and not isinstance(value, Packet)
            and value is not None
        ):
            raise ValueError(f"Invalid type for payload: {type(value)}")
        self.json["payload"] = value

    @property
    def source_ip(self):
        return self.json.get("sourceIP")

    @source_ip.setter
    def source_ip(self, value):
        self.json["sourceIP"] = value

    @property
    def source_mac(self):
        return self.json.get("sourceMAC")

    @source_mac.setter
    def source_mac(self, value):
        self.json["sourceMAC"] = value

    @property
    def starttime(self):
        return self.json.get("starttime")

    @property
    def status(self):
        return self.json.get("status", "")

    @status.setter
    def status(self, value):
        if not isinstance(value, str):
            raise TypeError(f"Invalid type for status: {type(value)}")
        self.json["status"] = value

    @property
    def statusmessage(self):
        return self.json.get("statusmessage", "")

    @statusmessage.setter
    def statusmessage(self, value):
        self.json["statusmessage"] = str(value)

    @property
    def ttl(self):
        return self.json.get("TTL")

    @ttl.setter
    def ttl(self, value):
        value = int(value)
        self.json["TTL"] = value

    def add_to_packet_list(self):
        """Convenience function for managing packets."""
        self.session.puzzle.packets.append(self)

    def remove_from_packet_list(self):
        """Convenience function for managing packets."""
        if "payload" in self.json and isinstance(self.json["payload"], Packet):
            # the payload is a packet.  Kill that packet the same way this was (whether failed or done)
            self.json["payload"].status = self.status
            self.json["payload"].remove_from_packet_list()
        # if self in self.session.puzzle.packets:
        self.session.puzzle.packets.remove(self)
        logger.debug(
            "removed packet. Packets left: %s",
            len(self.session.puzzle.packets),
        )

    def apply_possible_damage(self, tick_pct):
        """Damage the packet if near enough to microwave (wireless connection) or light (wired connection)."""
        # Find link that packet is traveling on.
        lnk = self.get_current_link()
        if lnk is None:
            logger.warning(
                "Unable to apply damage because no `Link` found for `Packet`: %s",
                self.json,
            )
            return

        devices = self.get_current_link_endpoint_devices()
        if devices is None or not isinstance(devices, tuple):
            return
        src_device, _ = devices
        sx, sy = src_device.location

        # List damage-causing devices in puzzle.
        risky_devices = []
        for dev_json in self.session.puzzle.devices:
            dev = device.Device(dev_json)
            if dev.mytype == "tree" and lnk.linktype == "wireless":
                risky_devices.append(dev)
            if dev.mytype == "microwave" and lnk.linktype == "wireless":
                risky_devices.append(dev)
            if dev.mytype == "fluorescent" and lnk.linktype != "wireless":
                risky_devices.append(dev)

        # We only need to calculate these values once.
        all_points = self.get_distance_points(tick_pct)

        # Check if each device is close enough to damage packet.
        for dev in risky_devices:
            # We need to check for damage.
            dx, dy = dev.location
            # calculate the centerpoint
            halfsize = int(
                dev.size / 2
            )  # all devices in EduNetworkBuilder were 100 size
            dx += halfsize
            dy += halfsize

            # for microwaves and fluorescent...
            damage_distance = 43
            if dev.mytype == "tree":
                # it needs to hit the tree.
                damage_distance = 9

            # Now compare locations to each point along the distance.
            for px, py in all_points:
                # NOTE: It seems unnecessary (or possibly erroneous) to
                # convert the distance() value below into an int, because
                # this would theoretically apply damage even when the
                # distance between the objects is just beyond the threshold
                # but happens to round down (when using int()) to the
                # threshold. However, changing this conversion might have
                # unintended consequences on already-designed puzzles. so it
                # has been left as an int accordingly.
                # Compare distance between device and packet with threshold.
                thedistance = int(get_puzzle_distance(px, py, dx, dy))
                if thedistance <= damage_distance:
                    self.health -= 1
                    self.damage_count += 1
                    if dev.mytype == "tree":
                        logger.debug(
                            "BOOM. Packet hit a tree. (%s) with a distance of %s; end of packet.",
                            dev.hostname,
                            thedistance,
                        )
                        session.print(
                            f"Packet Dropped: Wireless failed to reach other end: {lnk.hostname}"
                        )

                        self.status = "done"  # the packet dies silently
                        break
                    if self.health <= 0:
                        session.print(
                            f"Packet Dropped: Wireless failed to reach other end: {lnk.hostname}"
                        )
                        self.status = "done"  # the packet dies silently
                        break
            if self.health_init > self.health:
                logger.debug("Packet damaged: %s %s", self.packettype, self.health)

        # Check wireless links' packets' total distance from source.
        if lnk.linktype == "wireless":
            # Check the final end point, which is farthest from the source.
            px, py = all_points[-1]
            total_distance = int(get_puzzle_distance(px, py, sx, sy))
            if total_distance >= session.WirelessFailureDistance:
                logger.debug(
                    "Wireless signal too weak; packet on link %s from (%s, %s) to (%s, %s) dropped; total_distance=%s",
                    lnk.hostname,
                    sx,
                    sy,
                    px,
                    py,
                    total_distance,
                )
                session.print(
                    f"Packet Dropped: Wireless signal too weak across link {lnk.hostname}"
                )
                self.status = "done"

    def get_distance_points(self, tick_pct):
        """Returns a list of (x, y) points along the link route which will be applied during the next tick."""
        devices = self.get_current_link_endpoint_devices()
        if devices is None or not isinstance(devices, tuple):
            return None
        src_device, dest_device = devices
        sx, sy = src_device.location
        dx, dy = dest_device.location
        # We now have a line that the packet is somewhere on; calculate progress.
        deltax = (dx - sx) / 100
        deltay = (dy - sy) / 100

        points = []
        for dist_pct in range(int(self.distance), int(self.distance + tick_pct), 2):
            # Stop at 100% because the packet can only travel 100% of wire.
            if dist_pct > 100:
                break
            tx = sx + (deltax * dist_pct)
            ty = sy + (deltay * dist_pct)
            points.append((tx, ty))
        return points

    def get_current_link(self) -> Link | None:
        link_data = self.session.puzzle.link_from_name(self.packet_location)
        if link_data is None:
            return None  # We could not find the link
        return Link(link_data)

    def get_current_link_endpoint_devices(self):
        """Return tuple of (src_device, dest_device)."""
        src_nic, dest_nic = self.get_current_link_endpoint_nics()
        src_json = self.session.puzzle.device_from_uid(src_nic.my_id.host_id)
        dest_json = self.session.puzzle.device_from_uid(dest_nic.my_id.host_id)
        if None in (src_json, dest_json):
            return None
        return (device.Device(value=src_json), device.Device(value=dest_json))

    def get_current_link_endpoint_nics(self):
        """Return tuple of (SrcNic, DstNic)."""
        current_link = self.get_current_link()
        link_src_nic = current_link.src_nic
        link_dest_nic = current_link.dest_nic
        if self.direction == 2:
            link_dest_nic = current_link.src_nic
            link_src_nic = current_link.dest_nic
        src_nic_data = device.getDeviceNicFromLinkNicRec(link_src_nic.json)
        dest_nic_data = device.getDeviceNicFromLinkNicRec(link_dest_nic.json)
        return (Nic(src_nic_data), Nic(dest_nic_data))

    def __str__(self):
        return f"<packet: {self.packettype} from {self.source_ip} to {self.destination_ip}>"


def is_ipv6(string):
    """
    return True if the string is a valid IPv4 address.
    """
    try:
        ipaddress.IPv6Network(string)
        return True
    except ValueError:
        return False


def is_ipv4(string):
    """
    return True if the string is a valid IPv4 address.
    """
    try:
        ipaddress.IPv4Network(string)
        return True
    except ValueError:
        return False


def justIP(ip):
    """return just the IP address as a string, stripping the subnet if there was one"""
    if not isinstance(ip, str):
        ip = str(ip)  # change it to a string
    ip = re.sub("/.*", "", ip)
    return ip


def get_ip_range(start_ip, end_ip):
    """
    Generates a list of IP addresses between a start and end IP address (inclusive).
    """
    try:
        start = ipaddress.IPv4Address(start_ip)
        end = ipaddress.IPv4Address(end_ip)
    except ipaddress.AddressValueError:
        session.print("Invalid IP address format.")
        return []

    if start > end:
        session.print("Start IP address must be less than or equal to End IP address.")
        return []

    ip_list = []
    current_ip = start
    while current_ip <= end:
        ip_list.append(str(current_ip))
        current_ip += 1
    return ip_list


def isLocal(packetIP: IpAddress | str, interfaceIP: IpAddress | str):
    """Determine if the packet IP is considered local by the subnet/netmask on the interface IP
    Args:
        packetIP:str - a string IP (ipv6/ipv4); just an IP - no subnet
        interfaceIP:str - an IP/subnet, either iPv4 or ipv6"""
    t_packetIP = justIP(packetIP)
    try:
        ip = ipaddress.ip_address(t_packetIP)
        network = ipaddress.ip_network(
            interfaceIP, strict=False
        )  # The interface will have host bits set, so we choose false
        return ip in network
    except ValueError:
        # Handle invalid IP address or subnet format
        return False


def isBroadcast(packetIP: str, interfaceIP: str):
    """Determine if the packet IP is considered broadcast by the subnet/netmask on the interface IP
    Args:
        packetIP:str - a string IP (ipv6/ipv4); just an IP - no subnet
        interfaceIP:str - an IP/subnet, either iPv4 or ipv6"""
    t_packetIP = justIP(packetIP)
    try:
        ip = ipaddress.ip_address(t_packetIP)
        network = ipaddress.ip_network(
            interfaceIP, strict=False
        )  # The interface will have host bits set, so we choose false
        return str(ip) == str(network.broadcast_address)
    except ValueError:
        # Handle invalid IP address or subnet format
        return False


def is_broadcast_mac(mac: str):
    """Check to see if the mac address is the broadcast one. Should be FFFFFFFFFFFF"""
    return mac.replace(":", "").replace("-", "").upper() == BROADCAST_MAC


def isEmpty(iptocheck: str | ipaddress.IPv4Address):
    if isinstance(iptocheck, str) and justIP(iptocheck) == GENERIC_IP4:
        logger.debug("  Is empty")
        return True
    return isinstance(iptocheck, ipaddress.IPv4Address) and (
        iptocheck == ipaddress.IPv4Interface(f"{GENERIC_IP4}/0")
        or iptocheck == ipaddress.IPv4Address(GENERIC_IP4)
    )
