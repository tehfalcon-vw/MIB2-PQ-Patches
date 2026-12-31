// Local US Nav tuner capture -> unsegmented BAP properties -> DDP display.
#include "cluster_sim.hpp"
#include <iostream>
#include <sstream>
int main() {
  cluster_sim::Harness h;
  h.start();
  const auto &page=h.sim.channel(cluster_sim::ChannelId::Audio);
  const char *expected[]={"88.3","540","1170"};
  unsigned n=0;
  std::string line;
  const std::string prefix="LAB-BAP call requestByteSequence 49 21 7 bytes=";
  while (std::getline(std::cin,line)) {
    auto at=line.find(prefix);
    if (at==std::string::npos) continue;
    std::istringstream fields(line.substr(at+prefix.size()));
    unsigned size;
    std::string hex;
    if (!(fields>>size>>hex) || !size || size>72 || hex.size()!=4+2*size ||
        hex.compare(0,4,"hex=") || hex.find_first_not_of("0123456789abcdef",4)!=std::string::npos) return 2;
    uint8_t data[72];
    for (unsigned i=0;i<size;i++) data[i]=std::stoul(hex.substr(4+i*2,2),nullptr,16);
    if (!h.session.observeProperty(h.now,49,21,data,size)) return 3;
    h.advanceUntil(8000,20,[&](const auto &){return n<3 && page.hasText(expected[n]);});
    for (const auto &t:page.texts) std::cout<<t.text<<" ";
    std::cout<<"draws="<<page.drawsCommitted<<"\n";
    if (page.protocolErrors || h.session.overflow || n>=3 || !page.hasText(expected[n])) return 4;
    ++n;
  }
  return n==3 ? 0 : 5;
}
